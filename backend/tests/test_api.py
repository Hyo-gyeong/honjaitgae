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

from src.data.dataset import CLASSES
from src.models.nets import FrameNet


@pytest.fixture()
def client(tmp_path, monkeypatch):
    weights = tmp_path / "w.pt"
    torch.save(FrameNet(len(CLASSES), pretrained=False).state_dict(), weights)
    monkeypatch.setenv("HONJA_WEIGHTS", str(weights))
    monkeypatch.setenv("HONJA_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("HONJA_ADMIN_TOKEN", "test-token")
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
    adm = client.get("/admin/summary", headers={"X-Admin-Token": "test-token"}).json()
    assert adm["corrections"] == 1
    assert adm["pairs"][0]["corrected"] == CLASSES[other]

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
