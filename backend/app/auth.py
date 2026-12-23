"""로그인: 자체 로그인(이메일·비밀번호)과 소셜 로그인(카카오·네이버·구글).

로그인하면 무작위 토큰을 발급하고 DB에는 그 해시만 저장한다.
화면은 이 토큰을 Authorization: Bearer 헤더로 보낸다.
"""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from . import config, db

router = APIRouter(prefix="/auth", tags=["auth"])

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8

PROVIDERS = {
    "kakao": {"auth": "https://kauth.kakao.com/oauth/authorize", "token": "https://kauth.kakao.com/oauth/token",
              "me": "https://kapi.kakao.com/v2/user/me", "scope": None},
    "naver": {"auth": "https://nid.naver.com/oauth2.0/authorize", "token": "https://nid.naver.com/oauth2.0/token",
              "me": "https://openapi.naver.com/v1/nid/me", "scope": None},
    "google": {"auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
               "me": "https://openidconnect.googleapis.com/v1/userinfo", "scope": "openid email"},
}


def _later(**kw):
    return (datetime.now(timezone.utc) + timedelta(**kw)).isoformat(timespec="seconds")


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def hash_password(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_password(pw, stored):
    try:
        _, salt, h = stored.split("$")
    except (AttributeError, ValueError):
        return False
    got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(got.hex(), h)


def new_session(user_id):
    token = secrets.token_urlsafe(32)
    with db.conn() as c:
        c.execute("INSERT INTO sessions VALUES (?,?,?)", (_sha(token), user_id, _later(days=config.SESSION_DAYS)))
    return token


def find_or_create(provider, provider_id, email=None, pw_hash=None):
    with db.conn() as c:
        u = c.execute("SELECT id FROM users WHERE provider=? AND provider_id=?", (provider, provider_id)).fetchone()
        if u:
            return u["id"]
        return c.execute("INSERT INTO users (provider, provider_id, email, pw_hash, created_at) VALUES (?,?,?,?,?)",
                         (provider, provider_id, email, pw_hash, db.now())).lastrowid


def current_user(authorization: str = Header("")):
    """Authorization: Bearer <토큰>으로 로그인한 사용자를 찾는다."""
    token = authorization.removeprefix("Bearer ").strip()
    if token:
        with db.conn() as c:
            u = c.execute("SELECT u.id, u.provider, u.email FROM sessions s JOIN users u ON u.id=s.user_id "
                          "WHERE s.token_hash=? AND s.expires_at > ?", (_sha(token), db.now())).fetchone()
        if u:
            return dict(u)
    raise HTTPException(401, "로그인이 필요합니다.")


class Credentials(BaseModel):
    email: str
    password: str


class PasswordChange(BaseModel):
    current: str
    new: str


def _clean(body):
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "이메일 형식이 올바르지 않습니다.")
    return email


@router.post("/signup", status_code=201)
def signup(body: Credentials):
    email = _clean(body)
    if len(body.password) < MIN_PASSWORD:
        raise HTTPException(422, f"비밀번호는 {MIN_PASSWORD}자 이상이어야 합니다.")
    with db.conn() as c:
        if c.execute("SELECT 1 FROM users WHERE provider='local' AND provider_id=?", (email,)).fetchone():
            raise HTTPException(409, "이미 가입한 이메일입니다.")
    uid = find_or_create("local", email, email, hash_password(body.password))
    return {"token": new_session(uid)}


@router.post("/login")
def login(body: Credentials):
    email = _clean(body)
    with db.conn() as c:
        u = c.execute("SELECT id, pw_hash FROM users WHERE provider='local' AND provider_id=?", (email,)).fetchone()
    if not u or not check_password(body.password, u["pw_hash"]):
        raise HTTPException(401, "이메일 또는 비밀번호가 올바르지 않습니다.")
    return {"token": new_session(u["id"])}


@router.post("/logout")
def logout(authorization: str = Header("")):
    with db.conn() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (_sha(authorization.removeprefix("Bearer ").strip()),))
    return {"ok": True}


@router.get("/me")
def me(user=Depends(current_user)):
    return user


@router.post("/password")
def change_password(body: PasswordChange, user=Depends(current_user)):
    if user["provider"] != "local":
        raise HTTPException(400, "소셜 로그인 계정은 비밀번호가 없습니다.")
    if len(body.new) < MIN_PASSWORD:
        raise HTTPException(422, f"비밀번호는 {MIN_PASSWORD}자 이상이어야 합니다.")
    with db.conn() as c:
        stored = c.execute("SELECT pw_hash FROM users WHERE id=?", (user["id"],)).fetchone()["pw_hash"]
        if not check_password(body.current, stored):
            raise HTTPException(401, "현재 비밀번호가 올바르지 않습니다.")
        c.execute("UPDATE users SET pw_hash=? WHERE id=?", (hash_password(body.new), user["id"]))
    return {"ok": True}


@router.get("/providers")
def providers():
    """키가 설정된 소셜 로그인 제공자만 알려 준다."""
    return [p for p in PROVIDERS if config.OAUTH[p]["id"]]


def _redirect_uri(provider):
    return f"{config.API_URL}/auth/{provider}/callback"


def _need(provider):
    if provider not in PROVIDERS or not config.OAUTH[provider]["id"]:
        raise HTTPException(404, "사용할 수 없는 로그인 방식입니다.")
    return PROVIDERS[provider], config.OAUTH[provider]


@router.get("/{provider}/start")
def oauth_start(provider: str):
    p, key = _need(provider)
    state = secrets.token_urlsafe(16)  # 콜백이 우리가 시작한 요청인지 확인하는 값
    with db.conn() as c:
        c.execute("DELETE FROM oauth_states WHERE expires_at < ?", (db.now(),))
        c.execute("INSERT INTO oauth_states VALUES (?,?,?)", (state, provider, _later(minutes=10)))
    q = {"response_type": "code", "client_id": key["id"], "redirect_uri": _redirect_uri(provider), "state": state}
    if p["scope"]:
        q["scope"] = p["scope"]
    return RedirectResponse(f"{p['auth']}?{urlencode(q)}")


def _profile(provider, d):
    """제공자마다 다른 사용자 정보에서 (고유 ID, 이메일)을 꺼낸다."""
    if provider == "kakao":
        return str(d["id"]), d.get("kakao_account", {}).get("email")
    if provider == "naver":
        return str(d["response"]["id"]), d["response"].get("email")
    return str(d["sub"]), d.get("email")


def _back(**q):
    return RedirectResponse(f"{config.FRONTEND_URL}/login/callback#{urlencode(q)}")


@router.get("/{provider}/callback")
def oauth_callback(provider: str, code: str = "", state: str = "", error: str = ""):
    p, key = _need(provider)
    with db.conn() as c:
        ok = c.execute("DELETE FROM oauth_states WHERE state=? AND provider=? AND expires_at > ?",
                       (state, provider, db.now())).rowcount
    if error or not code:
        return _back(error="로그인을 취소했거나 제공자가 거절했습니다.")
    if not ok:
        return _back(error="로그인 요청이 만료되었습니다. 다시 시도해 주세요.")
    form = {"grant_type": "authorization_code", "client_id": key["id"], "redirect_uri": _redirect_uri(provider),
            "code": code, "state": state}
    if key["secret"]:
        form["client_secret"] = key["secret"]
    try:
        with httpx.Client(timeout=10) as h:
            tok = h.post(p["token"], data=form).raise_for_status().json()
            info = h.get(p["me"], headers={"Authorization": f"Bearer {tok['access_token']}"}).raise_for_status().json()
        pid, email = _profile(provider, info)
    except (httpx.HTTPError, KeyError):
        return _back(error="소셜 로그인 정보를 가져오지 못했습니다.")
    return _back(token=new_session(find_or_create(provider, pid, email)))
