"""혼자있개 백엔드 API.

실행(저장소 루트에서): uvicorn backend.app.main:app --port 8000
화면(Vercel)은 브라우저에서 이 API를 직접 부른다. 영상이 Vercel을 거치지 않으므로
Vercel 함수의 요청 크기 제한(4.5MB)에 걸리지 않는다.
"""
import hmac
import json
import uuid
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import auth, config, db, detector, inference, reports

BEHAVIORS = json.loads((Path(__file__).parent / "behaviors.json").read_text(encoding="utf-8"))


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="혼자있개 API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=config.ORIGINS, allow_methods=["*"], allow_headers=["*"],
    allow_private_network=True,  # 배포된 화면(https)에서 이 PC의 localhost로 요청할 때 필요
)
app.include_router(auth.router)


def user_key(user=Depends(auth.current_user)):
    """영상·리포트의 소유자 값. 로그인한 사용자 번호를 쓴다."""
    return str(user["id"])


class Away(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    reason: Literal["walk", "travel", "hospital", "care", "other"]  # 산책·여행·병원·맡김·기타


class Correction(BaseModel):
    label: int | None = Field(default=None, ge=0, lt=len(BEHAVIORS))  # None이면 수정 취소


def parse_away(raw):
    try:
        items = [Away(**a) for a in json.loads(raw or "[]")]
    except Exception:
        raise HTTPException(422, "이탈 구간 형식이 올바르지 않습니다.")
    if any(a.end <= a.start for a in items):
        raise HTTPException(422, "이탈 구간의 끝은 시작보다 뒤여야 합니다.")
    return [a.model_dump() for a in items]


def run(vid, path):
    """백그라운드 분석. 끝나면 영상 파일은 지운다."""
    try:
        duration, rows = inference.analyze(path, lambda p: db.set_status(vid, "processing", progress=p))
        db.save_windows(vid, rows)
        db.set_status(vid, "done", progress=1.0, duration=duration)
    except Exception as e:
        db.set_status(vid, "failed", error=str(e))
    finally:
        path.unlink(missing_ok=True)


def need_video(vid, user):
    v = db.get_video(vid)
    if v is None or v["user"] != user:
        raise HTTPException(404, "영상을 찾을 수 없습니다.")
    return v


@app.get("/health")
def health():
    return {"ok": True, "model": config.WEIGHTS.parent.name, "model_ready": config.WEIGHTS.exists(),
            "detector": detector.NAME, "hold_threshold": config.HOLD_THRESHOLD}


@app.get("/behaviors")
def behaviors():
    return BEHAVIORS


@app.post("/videos", status_code=202)
def upload(tasks: BackgroundTasks, file: UploadFile = File(...), recorded_on: date | None = Form(None),
           away: str = Form("[]"), x_user: str = Depends(user_key)):
    spans = parse_away(away)
    vid = uuid.uuid4().hex
    path = config.UPLOAD_DIR / f"{vid}{Path(file.filename or '').suffix[:8]}"
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    with path.open("wb") as out:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:  # 다 받기 전에 멈춰 디스크를 아낀다
                break
            out.write(chunk)
    if size > limit:
        path.unlink()
        raise HTTPException(413, f"영상은 {config.MAX_UPLOAD_MB}MB까지 올릴 수 있습니다.")
    db.create_video(vid, x_user, file.filename, (recorded_on or date.today()).isoformat(), spans)
    tasks.add_task(run, vid, path)
    return {"id": vid}


@app.get("/videos")
def videos(x_user: str = Depends(user_key)):
    return db.list_videos(x_user)


@app.get("/videos/{vid}")
def video(vid: str, x_user: str = Depends(user_key)):
    v = need_video(vid, x_user)
    if v["status"] == "done":
        v["summary"] = reports.summarize([{**w, "video_id": vid} for w in v["windows"]])
    return v


@app.put("/videos/{vid}/away")
def set_away(vid: str, away: list[Away], x_user: str = Depends(user_key)):
    need_video(vid, x_user)
    db.replace_away(vid, [a.model_dump() for a in away])
    return video(vid, x_user)


@app.post("/videos/{vid}/windows/{idx}/correction")
def correct(vid: str, idx: int, body: Correction, x_user: str = Depends(user_key)):
    need_video(vid, x_user)
    if not db.correct(vid, idx, x_user, body.label):
        raise HTTPException(404, "해당 구간이 없습니다.")
    return {"ok": True}


@app.get("/reports/compare")
def compare(period: Literal["day", "week", "month"] = "week", end: date | None = None,
            x_user: str = Depends(user_key)):
    return reports.compare(x_user, period, end or date.today())


@app.get("/reports/daily")
def report_daily(first: date, last: date, x_user: str = Depends(user_key)):
    if (last - first).days > 62:
        raise HTTPException(400, "날짜별 요약은 62일까지 볼 수 있습니다.")
    return reports.daily(x_user, first, last)


@app.get("/reports/average")
def report_average(end: date | None = None, x_user: str = Depends(user_key)):
    return reports.average(x_user, end or date.today())


@app.get("/reports/day")
def report_day(day: date | None = None, x_user: str = Depends(user_key)):
    return reports.day_compare(x_user, day or date.today())


@app.delete("/videos/{vid}", status_code=204)
def delete_video(vid: str, x_user: str = Depends(user_key)):
    v = need_video(vid, x_user)
    if v["status"] == "processing":
        raise HTTPException(409, "분석 중인 영상은 분석이 끝난 뒤 지울 수 있습니다.")
    db.delete_video(vid)


@app.get("/admin/summary")
def admin(x_admin_password: str = Header("")):
    if not config.ADMIN_PASSWORD:
        raise HTTPException(503, "관리자 비밀번호(HONJA_ADMIN_PASSWORD)가 설정되지 않았습니다.")
    if not hmac.compare_digest(x_admin_password.encode(), config.ADMIN_PASSWORD.encode()):
        raise HTTPException(401, "관리자 비밀번호가 올바르지 않습니다.")
    return reports.admin_summary()
