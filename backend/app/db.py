"""SQLite 저장소. 영상은 저장하지 않고 분석 결과와 수정 보고만 남긴다."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY, user TEXT, filename TEXT, recorded_on TEXT, created_at TEXT,
  status TEXT, progress REAL DEFAULT 0, error TEXT, duration REAL);
CREATE TABLE IF NOT EXISTS windows (
  video_id TEXT, idx INTEGER, start REAL, end REAL, label INTEGER, prob REAL, top3 TEXT,
  hold INTEGER, kind TEXT, user_label INTEGER, PRIMARY KEY (video_id, idx));
CREATE TABLE IF NOT EXISTS away (video_id TEXT, start REAL, end REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS corrections (
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, idx INTEGER, user TEXT,
  predicted INTEGER, prob REAL, corrected INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT, provider_id TEXT, email TEXT, pw_hash TEXT,
  created_at TEXT, UNIQUE (provider, provider_id));
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER, expires_at TEXT);
CREATE TABLE IF NOT EXISTS oauth_states (state TEXT PRIMARY KEY, provider TEXT, expires_at TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn():
    c = sqlite3.connect(config.DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    config.DATA.mkdir(parents=True, exist_ok=True)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with conn() as c:
        c.executescript(SCHEMA)


def create_video(vid, user, filename, recorded_on, away):
    with conn() as c:
        c.execute("INSERT INTO videos (id, user, filename, recorded_on, created_at, status) VALUES (?,?,?,?,?,?)",
                  (vid, user, filename, recorded_on, now(), "processing"))
        c.executemany("INSERT INTO away VALUES (?,?,?,?)", [(vid, a["start"], a["end"], a["reason"]) for a in away])


def set_status(vid, status, progress=None, error=None, duration=None):
    with conn() as c:
        c.execute("UPDATE videos SET status=?, progress=COALESCE(?, progress), error=?, duration=COALESCE(?, duration) "
                  "WHERE id=?", (status, progress, error, duration, vid))


def save_windows(vid, rows):
    with conn() as c:
        c.executemany("INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                      [(vid, r["idx"], r["start"], r["end"], r["label"], r["prob"], json.dumps(r["top3"]),
                        int(r["hold"]), r["kind"]) for r in rows])
    apply_away(vid)


def apply_away(vid):
    """이탈 구간과 절반 이상 겹치는 칸은 분석에서 뺀다."""
    with conn() as c:
        spans = c.execute("SELECT start, end FROM away WHERE video_id=?", (vid,)).fetchall()
        for w in c.execute("SELECT idx, start, end, label FROM windows WHERE video_id=?", (vid,)).fetchall():
            overlap = sum(max(0.0, min(w["end"], s["end"]) - max(w["start"], s["start"])) for s in spans)
            kind = "away" if overlap * 2 >= w["end"] - w["start"] else ("missing" if w["label"] is None else "analyze")
            c.execute("UPDATE windows SET kind=? WHERE video_id=? AND idx=?", (kind, vid, w["idx"]))


def replace_away(vid, away):
    with conn() as c:
        c.execute("DELETE FROM away WHERE video_id=?", (vid,))
        c.executemany("INSERT INTO away VALUES (?,?,?,?)", [(vid, a["start"], a["end"], a["reason"]) for a in away])
    apply_away(vid)


def get_video(vid):
    with conn() as c:
        v = c.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
        if v is None:
            return None
        ws = c.execute("SELECT * FROM windows WHERE video_id=? ORDER BY idx", (vid,)).fetchall()
        away = c.execute("SELECT start, end, reason FROM away WHERE video_id=? ORDER BY start", (vid,)).fetchall()
    return {**dict(v), "away": [dict(a) for a in away],
            "windows": [{**dict(w), "top3": json.loads(w["top3"]), "hold": bool(w["hold"])} for w in ws]}


def list_videos(user):
    with conn() as c:
        rows = c.execute("SELECT id, filename, recorded_on, created_at, status, progress, duration FROM videos "
                         "WHERE user=? ORDER BY created_at DESC", (user,)).fetchall()
    return [dict(r) for r in rows]


def windows_between(user, first, last):
    """기간(날짜 문자열, 양끝 포함) 안의 분석 완료 영상 기록."""
    with conn() as c:
        rows = c.execute("SELECT w.* FROM windows w JOIN videos v ON v.id=w.video_id WHERE v.user=? AND "
                         "v.status='done' AND v.recorded_on BETWEEN ? AND ? ORDER BY w.video_id, w.idx",
                         (user, first, last)).fetchall()
    return [dict(r) for r in rows]


def correct(vid, idx, user, label):
    """보호자 수정을 반영하고 관리자 집계용 보고를 남긴다. label이 None이면 수정을 취소한다."""
    with conn() as c:
        w = c.execute("SELECT label, prob FROM windows WHERE video_id=? AND idx=?", (vid, idx)).fetchone()
        if w is None:
            return False
        c.execute("UPDATE windows SET user_label=? WHERE video_id=? AND idx=?", (label, vid, idx))
        c.execute("INSERT INTO corrections (video_id, idx, user, predicted, prob, corrected, created_at) "
                  "VALUES (?,?,?,?,?,?,?)", (vid, idx, user, w["label"], w["prob"], label, now()))
    return True


def corrections():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM corrections ORDER BY id").fetchall()]


def window_counts():
    with conn() as c:
        return {r["video_id"]: r["n"] for r in
                c.execute("SELECT video_id, COUNT(*) n FROM windows WHERE kind='analyze' GROUP BY video_id")}
