"""백엔드 API 점검. 실행(저장소 루트): python -m pytest backend/tests -q

학습된 가중치 대신 무작위 가중치와 합성 영상을 쓰므로 예측 값 자체는 의미가 없다.
업로드 → 분석 → 이탈 구간 → 수정 보고 → 리포트 → 관리자 집계의 흐름과 로그인을 확인한다.
"""
import importlib
import json
from urllib.parse import parse_qs, urlparse

import cv2
import httpx
import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient

from src.data.clips import pick_windows
from src.data.dataset import CLASSES
from src.models.nets import ClipNet, FrameNet


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HONJA_MODEL", "areg")
    yield from make_client(tmp_path, monkeypatch)


@pytest.fixture()
def clip_client(tmp_path, monkeypatch):
    """HONJA_MODEL=clip(통합 크롭 R(2+1)D-18) 서버. 가중치는 무작위다."""
    weights = tmp_path / "c.pt"
    torch.save(ClipNet(len(CLASSES), pretrained=False).state_dict(), weights)
    monkeypatch.setenv("HONJA_MODEL", "clip")
    monkeypatch.setenv("HONJA_CLIP_WEIGHTS", str(weights))
    yield from make_client(tmp_path, monkeypatch)


def make_client(tmp_path, monkeypatch):
    weights = tmp_path / "w.pt"
    torch.save(FrameNet(len(CLASSES), pretrained=False).state_dict(), weights)
    monkeypatch.setenv("HONJA_WEIGHTS", str(weights))
    monkeypatch.setenv("HONJA_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("HONJA_ADMIN_PASSWORD", "test-password")
    monkeypatch.setenv("HONJA_ADMIN_USER", "admin")
    monkeypatch.setenv("KAKAO_CLIENT_ID", "kakao-test-id")
    for k in ("KAKAO_CLIENT_SECRET", "NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
              "HONJA_API_URL", "HONJA_FRONTEND_URL", "HONJA_ORIGINS"):
        monkeypatch.setenv(k, "")  # backend/.env의 실제 키를 테스트에 쓰지 않는다
    monkeypatch.setenv("HONJA_DETECTOR", "full")  # 합성 영상에는 반려견이 없다
    from backend.app import config, detector, inference, main
    for m in (config, detector, inference, main):  # 바꾼 환경 변수를 반영한다
        importlib.reload(m)
    with TestClient(main.app) as c:
        yield c


def make_video(path, seconds=6, fps=10):
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (160, 120))
    rng = np.random.default_rng(0)
    for _ in range(seconds * fps):
        out.write(rng.integers(0, 255, (120, 160, 3), dtype=np.uint8))
    out.release()


def signup(client, email):
    r = client.post("/auth/signup", json={"email": email, "password": "password1"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def upload(client, path, auth, **form):
    with open(path, "rb") as f:
        return client.post("/videos", files={"file": ("dog.mp4", f, "video/mp4")}, data=form, headers=auth)


def test_flow(client, tmp_path):
    u1, u2 = signup(client, "a@test.com"), signup(client, "b@test.com")
    make_video(tmp_path / "dog.mp4")
    away = json.dumps([{"start": 0, "end": 2, "reason": "walk"}])
    r = upload(client, tmp_path / "dog.mp4", u1, recorded_on="2026-12-21", away=away)
    assert r.status_code == 202
    vid = r.json()["id"]

    v = client.get(f"/videos/{vid}", headers=u1).json()
    assert v["status"] == "done", v.get("error")
    assert [w["kind"] for w in v["windows"]] == ["away", "analyze", "analyze"]
    assert v["summary"]["away_sec"] == 2
    assert not list((tmp_path / "data" / "uploads").iterdir())  # 분석 후 영상 삭제
    assert client.get(f"/videos/{vid}", headers=u2).status_code == 404  # 남의 영상

    w = v["windows"][1]
    other = (w["label"] + 1) % len(CLASSES)
    assert client.post(f"/videos/{vid}/windows/1/correction", json={"label": other},
                       headers=u1).json() == {"ok": True}

    rep = client.get("/reports/compare?period=week&end=2026-12-21", headers=u1).json()
    assert rep["current"]["analyzed_sec"] == 4
    assert rep["previous"]["analyzed_sec"] == 0
    assert sum(b["count"] for b in rep["current"]["behaviors"]) >= 1

    assert client.get("/admin/summary").status_code == 401
    assert client.post("/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.post("/admin/login", json={"username": "other", "password": "test-password"}).status_code == 401
    admin_token = client.post("/admin/login", json={"username": "admin", "password": "test-password"}).json()["token"]
    admin_h = {"X-Admin-Token": admin_token}
    assert client.get("/admin/summary", headers=u1).status_code == 401  # 보호자 토큰으로는 열리지 않는다
    adm = client.get("/admin/summary", headers=admin_h).json()
    assert adm["corrections"] == 1
    assert adm["pairs"][0]["corrected"] == CLASSES[other]
    assert adm["user_error"]["summary"]["reporters"] == 1
    assert adm["user_error"]["dense_videos"] == []  # 분석 칸이 10칸 미만인 짧은 영상은 '영상 대부분 수정'으로 보지 않는다
    assert client.get("/admin/summary?q=없는영상이름", headers=admin_h).json()["corrections"] == 0
    assert client.get(f"/admin/summary?user={adm['model_error'][0]['user'] if adm['model_error'] else 'x'}&start=2000-01-01", headers=admin_h).status_code == 200
    assert client.get("/admin/summary?start=2999-01-01", headers=admin_h).json()["corrections"] == 0
    assert client.post("/admin/logout", headers=admin_h).status_code == 204
    assert client.get("/admin/summary", headers=admin_h).status_code == 401

    r = client.put(f"/videos/{vid}/away", json=[], headers=u1).json()
    assert r["windows"][0]["kind"] == "analyze"


def test_bad_input(client, tmp_path):
    u1 = signup(client, "a@test.com")
    (tmp_path / "x.mp4").write_bytes(b"not a video")
    vid = upload(client, tmp_path / "x.mp4", u1).json()["id"]
    v = client.get(f"/videos/{vid}", headers=u1).json()
    assert v["status"] == "failed" and v["error"]

    bad = json.dumps([{"start": 5, "end": 1, "reason": "walk"}])
    assert upload(client, tmp_path / "x.mp4", u1, away=bad).status_code == 422


def test_local_login(client):
    assert client.get("/videos").status_code == 401  # 로그인 없이는 막힌다
    auth = signup(client, "Me@Test.com ")
    assert client.post("/auth/signup", json={"email": "me@test.com", "password": "password1"}).status_code == 409
    assert client.post("/auth/signup", json={"email": "x@test.com", "password": "short"}).status_code == 422
    assert client.post("/auth/signup", json={"email": "not-email", "password": "password1"}).status_code == 422
    assert client.post("/auth/login", json={"email": "me@test.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/auth/login", json={"email": "me@test.com", "password": "password1"}).status_code == 200
    assert client.get("/auth/me", headers=auth).json()["email"] == "me@test.com"

    assert client.post("/auth/password", json={"current": "wrong-pass", "new": "password2"},
                       headers=auth).status_code == 401
    assert client.post("/auth/password", json={"current": "password1", "new": "password2"},
                       headers=auth).status_code == 200
    assert client.post("/auth/login", json={"email": "me@test.com", "password": "password2"}).status_code == 200

    client.post("/auth/logout", headers=auth)
    assert client.get("/auth/me", headers=auth).status_code == 401


def test_social_login(client, monkeypatch):
    from backend.app import auth
    assert client.get("/auth/providers").json() == ["kakao"]  # 키가 있는 제공자만
    assert client.get("/auth/naver/start", follow_redirects=False).status_code == 404

    start = client.get("/auth/kakao/start", follow_redirects=False)
    q = parse_qs(urlparse(start.headers["location"]).query)
    assert q["client_id"] == ["kakao-test-id"]
    assert q["redirect_uri"] == ["http://localhost:8000/auth/kakao/callback"]

    def fake(request):  # 카카오 서버 대신 응답한다
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "at"})
        return httpx.Response(200, json={"id": 12345, "kakao_account": {"email": "k@test.com"}})
    real = httpx.Client
    monkeypatch.setattr(auth.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(fake), **kw))

    bad = client.get("/auth/kakao/callback?code=c&state=forged", follow_redirects=False)
    assert "error=" in bad.headers["location"]
    done = client.get(f"/auth/kakao/callback?code=c&state={q['state'][0]}", follow_redirects=False)
    frag = parse_qs(urlparse(done.headers["location"]).fragment)
    assert done.headers["location"].startswith("http://localhost:3000/login/callback#")
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {frag['token'][0]}"}).json()
    assert me["provider"] == "kakao" and me["email"] == "k@test.com"
    # 같은 state는 두 번 쓸 수 없다
    again = client.get(f"/auth/kakao/callback?code=c&state={q['state'][0]}", follow_redirects=False)
    assert "error=" in again.headers["location"]


def test_pick_windows():
    """⑤ 창 고르기: 4장 간격 + 구간 마지막 8장(중복 없음), 시간 공백에서 끊기, 8장 중 4장 이상 검출."""
    def starts(ms, det=None):
        det = det or [True] * len(ms)
        items = [(i, t, (0, 0, 1, 1) if d else None, None) for i, (t, d) in enumerate(zip(ms, det))]
        return [w[0][0] for w in pick_windows(items)]

    step = lambda n, t0=0: [t0 + 200 * i for i in range(n)]  # noqa: E731
    assert starts(step(11)) == [0, 3]          # 4장 간격 0 + 마지막 8장(3~10)
    assert starts(step(12)) == [0, 4]          # 마지막 8장이 이미 있으면 더하지 않는다
    assert starts(step(7)) == []
    assert starts(step(10) + step(8, 3000)) == [0, 2, 10]  # 1.2초 공백에서 구간을 끊고 잇지 않는다
    assert starts(step(8), [True] * 3 + [False] * 5) == []
    assert starts(step(8), [True] * 4 + [False] * 4) == [0]


def test_clip_windows():
    """클립 가운데 시각의 2초 칸에 넣고, 칸마다 확률 평균 → 0.4 기준. 클립이 없는 칸은 판정 불가."""
    from backend.app import inference
    hi, lo = np.full(13, 0.5 / 12), np.full(13, 0.7 / 12)
    hi[3], lo[5] = 0.5, 0.3   # hi: 3번 행동 0.5, lo: 5번 행동 0.3(최고값이 0.4 미만)
    rows = inference.clip_windows([(0.0, 1.4, hi), (0.8, 2.2, hi), (2.4, 3.8, lo)], 6.0)
    assert [r["kind"] for r in rows] == ["analyze", "analyze", "missing"]
    assert rows[0]["label"] == 3 and not rows[0]["hold"]   # 가운데 0.7초·1.5초 → 0~2초 칸
    assert rows[1]["hold"] and rows[1]["prob"] < 0.4        # 가운데 3.1초 → 2~4초 칸, 확신 낮음
    assert rows[2]["label"] is None and rows[2]["top3"] == []


def test_clip_flow(clip_client, tmp_path):
    """HONJA_MODEL=clip으로 업로드 → 분석 → 리포트. 응답 형식은 기본 모델과 같다."""
    from backend.app import inference
    auth = signup(clip_client, "c@test.com")
    make_video(tmp_path / "dog.mp4")  # 6초, 10fps → 5fps 30장
    _, clips = inference.clip_probs(tmp_path / "dog.mp4")
    assert [round(c[0], 1) for c in clips] == [0.0, 0.8, 1.6, 2.4, 3.2, 4.0, 4.4]  # 마지막 8장은 22~29번
    assert all(abs(c[1] - c[0] - 1.4) < 1e-6 for c in clips)
    vid = upload(clip_client, tmp_path / "dog.mp4", auth, recorded_on="2026-12-21").json()["id"]
    v = clip_client.get(f"/videos/{vid}", headers=auth).json()
    assert v["status"] == "done", v.get("error")
    assert [w["kind"] for w in v["windows"]] == ["analyze"] * 3
    assert all(len(w["top3"]) == 3 and isinstance(w["hold"], bool) for w in v["windows"])
    rep = clip_client.get("/reports/compare?period=week&end=2026-12-21", headers=auth).json()
    assert rep["current"]["analyzed_sec"] == 6


def test_simulated_notice(client, tmp_path):
    """이름이 '[시뮬레이션]'으로 시작하는 기록이 있는 기간만 리포트에 simulated가 켜진다."""
    auth = signup(client, "sim@example.com")
    path = tmp_path / "v.mp4"
    make_video(path)
    with open(path, "rb") as f:
        r = client.post("/videos", files={"file": ("[시뮬레이션] 깨봉이.mp4", f, "video/mp4")},
                        data={"recorded_on": "2026-12-20"}, headers=auth)
    assert r.status_code == 202, r.text
    rep = client.get("/reports/compare?period=week&end=2026-12-21", headers=auth).json()
    assert rep["current"]["simulated"] is True
    assert rep["previous"]["simulated"] is False


def test_average_compare_delete(client, tmp_path):
    """평균·날짜 비교·날짜별 요약이 같은 기록을 같게 세고, 삭제하면 결과에서 빠진다."""
    auth = signup(client, "avg@example.com")
    make_video(tmp_path / "dog.mp4")
    vid = upload(client, tmp_path / "dog.mp4", auth, recorded_on="2026-12-20").json()["id"]
    assert client.get(f"/videos/{vid}", headers=auth).json()["status"] == "done"

    days = client.get("/reports/daily?first=2026-12-19&last=2026-12-21", headers=auth).json()
    assert [d["analyzed_sec"] for d in days] == [0, 6, 0]
    avg = client.get("/reports/average?end=2026-12-21", headers=auth).json()
    assert avg["day30"]["analyzed_sec"] == 6 and avg["day30"]["days"] == 1
    assert len(avg["series"]) == 30 and len(avg["months"]) == 12
    assert avg["year"]["analyzed_sec"] == 6
    day = client.get("/reports/day?day=2026-12-21", headers=auth).json()
    assert day["day"]["analyzed_sec"] == 0 and day["day30"]["analyzed_sec"] == 6
    assert day["insights"] == []  # 분석 10분 미만인 날은 특이점을 고르지 않는다

    other = signup(client, "other@example.com")
    assert client.delete(f"/videos/{vid}", headers=other).status_code == 404  # 남의 기록
    assert client.delete(f"/videos/{vid}", headers=auth).status_code == 204
    assert client.get(f"/videos/{vid}", headers=auth).status_code == 404
    avg = client.get("/reports/average?end=2026-12-21", headers=auth).json()
    assert avg["day30"]["analyzed_sec"] == 0  # 지운 날의 요약을 다시 계산한다
