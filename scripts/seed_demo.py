"""발표용 시뮬레이션 기록(가상 데이터)을 분석 서버 DB에 넣는다. 실제 관찰 기록이 아니다.

- 반려견 '깨봉이'의 2026-01-01 ~ 2026-12-27, 하루 3~4개 영상(영상당 8~12분).
- 평범한 하루는 쉬는 자세(엎드리기·눕기·앉기)가 많고 걷기·꼬리 흔들기가 섞인다.
  봄·가을은 걷기·뛰기가 조금 많고 여름·겨울은 조금 적다. 날마다 행동 비율이 ±12% 안에서 흔들린다.
  12-27 하루만 몸 긁기를 평소보다 많이 넣어 특이점 요약을 보여 준다.
- 영상 이름은 config.SIM_PREFIX('[시뮬레이션]')로 시작한다. 리포트는 이 기록이 섞인 기간에 안내 문구를 띄운다.
- 같은 시드로 항상 같은 기록을 만든다. 다시 실행하면 기존 시뮬레이션 기록을 지우고 새로 넣는다.

관리자 화면용(--admin): 가상 보호자 8명(로그인할 수 없는 'sim' 계정)이 2026-11-15 ~ 12-27에 올린 짧은 영상과
  판정 수정 보고. 자주 헷갈리는 행동 쌍, AI가 70% 이상 확신했는데 고쳐진 칸, 같은 칸을 번복한 수정,
  한 영상의 절반 이상을 고친 경우가 들어간다.

넣기(저장소 루트, 서버를 켜 둔 채 실행해도 된다): python scripts/seed_demo.py --user 1
관리자 화면용 넣기:                              python scripts/seed_demo.py --admin
지우기:                                          python scripts/seed_demo.py --user 1 --remove / --admin --remove
--user는 users 테이블의 id다.
"""
import argparse
import random
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import config, db  # noqa: E402
from src.data.dataset import CLASSES  # noqa: E402

FIRST, LAST = date(2026, 1, 1), date(2026, 12, 27)
DOG = "깨봉이"
REST = {"BODYLOWER", "LYING", "SIT"}
# 평범한 하루의 시간 비율
SHARE = {"LYING": .30, "BODYLOWER": .22, "SIT": .12, "WALKRUN": .12, "TAILING": .07, "FOOTUP": .03,
         "HEADING": .03, "BODYSCRATCH": .02, "TURN": .02, "BODYSHAKE": .02, "FEETUP": .02, "TAILLOW": .02,
         "MOUNTING": .01}
SPIKE_DAY, SPIKE = date(2026, 12, 27), {"BODYSCRATCH": .12}
# 달별 걷기·뛰기 배수(1월 ~ 12월)
WALK = [.75, .8, 1.0, 1.2, 1.25, 1.0, .85, .85, 1.1, 1.25, 1.05, .8]
SLOTS = [("아침", "08:10"), ("점심", "12:30"), ("오후", "15:40"), ("저녁", "19:20")]


def remove(user):
    with db.conn() as c:
        ids = [r["id"] for r in c.execute("SELECT id FROM videos WHERE user=? AND filename LIKE ?",
                                          (user, config.SIM_PREFIX + "%"))]
        for t in ("windows", "away", "corrections"):
            c.executemany(f"DELETE FROM {t} WHERE video_id=?", [(i,) for i in ids])
        c.executemany("DELETE FROM videos WHERE id=?", [(i,) for i in ids])
    return len(ids)


SIM_PROVIDER, SIM_USERS = "sim", 8
# 보호자가 자주 고치는 방향(AI 판정 → 보호자 수정)과 가중치
CONFUSE = [("SIT", "BODYLOWER", 6), ("BODYLOWER", "LYING", 5), ("LYING", "BODYLOWER", 3), ("TURN", "WALKRUN", 4),
           ("BODYSHAKE", "BODYSCRATCH", 3), ("TAILING", "WALKRUN", 2), ("FOOTUP", "FEETUP", 2), ("HEADING", "SIT", 1)]


def remove_admin():
    """가상 보호자 계정과 그 계정의 기록을 지운다."""
    with db.conn() as c:
        users = [str(r["id"]) for r in c.execute("SELECT id FROM users WHERE provider=?", (SIM_PROVIDER,))]
    n = sum(remove(u) for u in users)
    with db.conn() as c:
        c.executemany("DELETE FROM sessions WHERE user_id=?", [(u,) for u in users])
        c.execute("DELETE FROM users WHERE provider=?", (SIM_PROVIDER,))
    return len(users), n


def seed_admin():
    rng = random.Random(20261228)
    n_videos = n_corr = 0
    for k in range(1, SIM_USERS + 1):
        with db.conn() as c:
            uid = str(c.execute("INSERT INTO users (provider, provider_id, email, pw_hash, created_at) VALUES (?,?,?,?,?)",
                                (SIM_PROVIDER, f"sim-{k:02d}", f"sim-{k:02d}@simulation.invalid", None,
                                 "2026-11-15T09:00:00+09:00")).lastrowid)
        dense_at = rng.randrange(4) if k in (3, 6) else None  # 이 보호자는 한 영상의 절반 이상을 고친다
        for j in range(rng.randint(4, 7)):
            day = date(2026, 11, 15) + timedelta(days=rng.randint(0, 42))
            duration = 60.0 if j == dense_at else float(rng.randint(18, 36) * 10)  # 수정이 몰린 영상은 1분짜리
            n = int(duration // config.WINDOW_SEC)
            rows = [window(rng, i, c, st) for i, (c, st) in enumerate(episodes(rng, SHARE, n))]
            # 고칠 칸 고르기: 헷갈리는 쌍의 AI 판정 칸 중 일부. 확신이 낮은 칸이 더 많이 고쳐진다
            fixes = []
            for r in rows:
                if r["kind"] != "analyze":
                    continue
                pairs = [(b, w) for a, b, w in CONFUSE if CLASSES[r["label"]] == a]
                # 쉬는 자세는 칸이 많아 드물게, 짧은 움직임은 더 자주 고친다
                if pairs and (j == dense_at or rng.random() < (0.01 if CLASSES[r["label"]] in REST else 0.12)):
                    r["prob"] = rng.uniform(0.42, 0.78)
                    r["hold"] = False
                    r["top3"][0][1] = round(r["prob"], 4)
                    fixes.append((r["idx"], CLASSES.index(rng.choices([b for b, _ in pairs], [w for _, w in pairs])[0])))
            if j == dense_at:  # 절반 이상을 고치도록 나머지 분석 칸도 고친다
                rest = [r for r in rows if r["kind"] == "analyze" and r["idx"] not in dict(fixes)]
                need = max(0, sum(r["kind"] == "analyze" for r in rows) // 2 + 2 - len(fixes))
                fixes += [(r["idx"], (r["label"] + 1) % len(CLASSES)) for r in rest[:need]]
            vid = uuid.uuid4().hex
            db.create_video(vid, uid, f"{config.SIM_PREFIX} 보호자{k:02d} {day:%m-%d}.mp4", day.isoformat(), [])
            db.save_windows(vid, rows)
            db.set_status(vid, "done", progress=1.0, duration=duration)
            if fixes and rng.random() < 0.3:  # 번복: 처음에 다른 행동으로 고쳤다가 다시 고친다
                idx, lab = fixes[0]
                db.correct(vid, idx, uid, (lab + 3) % len(CLASSES))
                n_corr += 1
            for idx, lab in fixes:
                db.correct(vid, idx, uid, lab)
                n_corr += 1
            with db.conn() as c:
                stamp = f"{day.isoformat()}T{rng.randint(18, 22)}:{rng.randint(0, 59):02d}:00+09:00"
                c.execute("UPDATE videos SET created_at=? WHERE id=?", (stamp, vid))
                c.execute("UPDATE corrections SET created_at=? WHERE video_id=?", (stamp, vid))
            n_videos += 1
    return n_videos, n_corr


def episodes(rng, share, n):
    """칸 n개를 행동 묶음으로 채운다. 쉬는 자세는 길게, 움직임은 짧게 이어진다.
    판단 보류·판정 불가는 묶음 단위로 정해, 한 행동이 중간에 잘게 끊겨 여러 번으로 세지지 않게 한다."""
    codes, weights = list(share), list(share.values())
    out = []
    while len(out) < n:
        code = rng.choices(codes, weights)[0]
        u = rng.random()
        state = "missing" if u < 0.03 else "hold" if u < 0.15 else "ok"  # 판정 불가: 개가 화면에 없거나 가려짐
        out += [(code, state)] * (rng.randint(5, 30) if code in REST else rng.randint(1, 5))
    return out[:n]


def window(rng, idx, code, state):
    start, end = idx * config.WINDOW_SEC, (idx + 1) * config.WINDOW_SEC
    if state == "missing":
        return dict(idx=idx, start=start, end=end, label=None, prob=None, top3=[], hold=False, kind="missing")
    label = CLASSES.index(code)
    hold = state == "hold"
    prob = rng.uniform(0.25, 0.39) if hold else rng.uniform(0.5, 0.97)
    others = rng.sample([i for i in range(len(CLASSES)) if i != label], 2)
    rest = 1 - prob
    p2 = round(rng.uniform(0.4, 0.7) * rest, 4)
    p3 = round(min(p2, rng.uniform(0.2, 0.5) * rest), 4)
    return dict(idx=idx, start=start, end=end, label=label, prob=prob,
                top3=[[label, round(prob, 4)], [others[0], p2], [others[1], p3]], hold=hold, kind="analyze")


def seed(user):
    rng = random.Random(20261229)
    n_videos = 0
    day = FIRST
    while day <= LAST:
        share = {k: v * rng.uniform(.88, 1.12) for k, v in SHARE.items()}
        share["WALKRUN"] *= WALK[day.month - 1]
        share.update(SPIKE if day == SPIKE_DAY else {})
        for part, hm in rng.sample(SLOTS, rng.choice([3, 4])):
            duration = float(rng.randint(48, 72) * 10)
            n = int(duration // config.WINDOW_SEC)
            away = []
            if rng.random() < 0.25:  # 보호자가 표시한 이탈(산책 등)
                s = rng.randint(10, n - 40) * config.WINDOW_SEC
                away = [{"start": s, "end": s + rng.randint(15, 30) * config.WINDOW_SEC, "reason": "walk"}]
            vid = uuid.uuid4().hex
            name = f"{config.SIM_PREFIX} {DOG} {day:%m-%d} {part}.mp4"
            db.create_video(vid, user, name, day.isoformat(), away)
            db.save_windows(vid, [window(rng, i, c, st) for i, (c, st) in enumerate(episodes(rng, share, n))])
            db.set_status(vid, "done", progress=1.0, duration=duration)
            with db.conn() as c:  # 목록이 촬영 순서로 보이게 등록 시각을 촬영 시각으로 맞춘다
                c.execute("UPDATE videos SET created_at=? WHERE id=?", (f"{day.isoformat()}T{hm}:00+09:00", vid))
            n_videos += 1
        day += timedelta(days=1)
    return n_videos


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--user", help="users 테이블의 id")
    ap.add_argument("--admin", action="store_true", help="관리자 화면용 가상 보호자 기록")
    ap.add_argument("--remove", action="store_true", help="시뮬레이션 기록만 지운다")
    a = ap.parse_args()
    db.init()
    if a.admin:
        users, n = remove_admin()
        print(f"기존 가상 보호자 {users}명과 영상 {n}개를 지웠습니다.")
        if not a.remove:
            v, cnt = seed_admin()
            print(f"가상 보호자 {SIM_USERS}명, 영상 {v}개, 수정 보고 {cnt}건을 넣었습니다. DB: {config.DB_PATH}")
        return
    if not a.user:
        sys.exit("--user 또는 --admin을 주세요.")
    with db.conn() as c:
        if c.execute("SELECT 1 FROM users WHERE id=?", (a.user,)).fetchone() is None:
            sys.exit(f"users 테이블에 id {a.user}가 없습니다.")
    print(f"기존 시뮬레이션 영상 {remove(a.user)}개를 지웠습니다.")
    if not a.remove:
        print(f"{FIRST} ~ {LAST} 시뮬레이션 영상 {seed(a.user)}개를 넣었습니다. DB: {config.DB_PATH}")


if __name__ == "__main__":
    main()
