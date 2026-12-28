"""하루·주간·월간 요약과 기간 비교, 평균·날짜 비교·특이점, 관리자 수정 집계."""
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from src.data.dataset import CLASSES

from . import config, db

REST = {"BODYLOWER", "LYING", "SIT"}


def final_label(w):
    """보호자 수정값이 있으면 그것을, 없으면 보류가 아닌 AI 판정을 쓴다."""
    if w["user_label"] is not None:
        return w["user_label"]
    return None if w["hold"] else w["label"]


def summarize(rows):
    """분석 시간 대비 비율과 시간당 횟수로 요약한다. 이탈·미검출 칸은 빼고 따로 센다."""
    sec, other, count = Counter(), Counter(), Counter()
    prev = (None, None)  # (영상, 행동): 같은 행동이 이어지면 한 번으로 센다
    for w in rows:
        span = w["end"] - w["start"]
        if w["kind"] != "analyze":
            other[w["kind"]] += span
            prev = (w["video_id"], None)
            continue
        lab = final_label(w)
        if lab is None:
            other["hold"] += span
        else:
            sec[lab] += span
            if prev != (w["video_id"], lab):
                count[lab] += 1
        prev = (w["video_id"], lab)
    analyzed = sum(sec.values()) + other["hold"]
    hours = analyzed / 3600
    rest = sum(s for k, s in sec.items() if CLASSES[k] in REST)
    return {
        "analyzed_sec": analyzed, "away_sec": other["away"], "missing_sec": other["missing"], "hold_sec": other["hold"],
        "rest_ratio": rest / analyzed if analyzed else None,
        "behaviors": [{"code": c, "sec": sec[i], "count": count[i],
                       "share": sec[i] / analyzed if analyzed else None,
                       "per_hour": count[i] / hours if hours else None} for i, c in enumerate(CLASSES)],
    }


def period(kind, end):
    """kind 기간의 (시작, 끝)과 바로 앞 기간을 돌려준다."""
    if kind == "day":
        cur = (end, end)
    elif kind == "week":
        cur = (end - timedelta(days=6), end)
    else:
        first = end.replace(day=1)
        cur = (first, end)
        prev_end = first - timedelta(days=1)
        return cur, (prev_end.replace(day=1), prev_end)
    n = (cur[1] - cur[0]).days + 1
    return cur, (cur[0] - timedelta(days=n), cur[0] - timedelta(days=1))


def compare(user, kind, end: date):
    cur, prev = period(kind, end)
    out = {}
    for name, (a, b) in (("current", cur), ("previous", prev)):
        out[name] = {"from": a.isoformat(), "to": b.isoformat(),
                     "simulated": db.has_simulated(user, a.isoformat(), b.isoformat()),
                     **summarize(db.windows_between(user, a.isoformat(), b.isoformat()))}
    for c, p in zip(out["current"]["behaviors"], out["previous"]["behaviors"]):
        c["change"] = (c["per_hour"] - p["per_hour"]) / p["per_hour"] if c["per_hour"] is not None and p["per_hour"] else None
    return out


KST = timezone(timedelta(hours=9))
DENSE_MIN = 10  # 분석 칸이 10칸(20초) 이상인 영상만 '영상 대부분 수정'으로 본다. 짧은 영상은 한두 칸만 고쳐도 비율이 튄다


def _label(i):
    return "판단 보류" if i is None else f"{NAMES.get(CLASSES[i], CLASSES[i])} {CLASSES[i]}"


def _match(r, q, user, start, end):
    """검색 조건에 맞는 보고인지. 검색어는 보고 번호·사용자 ID·영상 이름·촬영일·보고일·행동 이름·코드 어디에 있어도 된다."""
    day = r["created_at"][:10]
    if (user and r["user"] != user) or (start and day < start) or (end and day > end):
        return False
    if not q:
        return True
    hay = " ".join([str(r["id"]), r["user"], r["filename"] or "", r["recorded_on"] or "", day,
                    _label(r["predicted"]), _label(r["corrected"])]).lower()
    return all(w in hay for w in q.lower().split())


def admin_summary(q="", user="", start="", end=""):
    """모델 오류 후보와 사용자 입력 오류 후보를 나눠 집계한다. 검색 조건이 있으면 맞는 보고만으로 다시 집계한다."""
    rows = db.corrections()
    for r in rows:  # 보고 시각을 한국 시간으로 맞춰 날짜 표시와 최근순 정렬이 어긋나지 않게 한다
        r["created_at"] = datetime.fromisoformat(r["created_at"]).astimezone(KST).isoformat(timespec="seconds")
    rows = [r for r in rows if _match(r, q.strip(), user.strip(), start, end)]
    last = {}
    by_window = defaultdict(list)
    for r in rows:
        key = (r["video_id"], r["idx"])
        by_window[key].append(r["corrected"])
        last[key] = r
    pairs = defaultdict(lambda: {"count": 0, "users": set()})
    for r in last.values():
        if r["corrected"] is not None and r["predicted"] is not None:
            p = pairs[(r["predicted"], r["corrected"])]
            p["count"] += 1
            p["users"].add(r["user"])
    total = db.window_counts()
    per_video = Counter(v for v, _ in last)
    with db.conn() as c:
        sim = {r[0] for r in c.execute("SELECT id FROM videos WHERE filename LIKE ?", (config.SIM_PREFIX + "%",))}
    newest = lambda x: (x["created_at"], x["id"])  # noqa: E731
    model_error = sorted((r for r in last.values() if r["prob"] is not None and r["prob"] >= config.HIGH_PROB
                          and r["corrected"] is not None and r["corrected"] != r["predicted"]), key=newest, reverse=True)
    flip = sorted(({"id": last[k]["id"], "user": last[k]["user"], "video_id": k[0], "idx": k[1],
                    "filename": last[k]["filename"], "start": last[k]["start"], "end": last[k]["end"],
                    "history": h, "created_at": last[k]["created_at"]}
                   for k, h in by_window.items() if len(set(h)) > 1), key=newest, reverse=True)
    dense = []
    for v, n in per_video.items():
        if total.get(v, 0) >= DENSE_MIN and n / total[v] >= 0.5:
            r = max((x for k, x in last.items() if k[0] == v), key=newest)
            dense.append({"id": r["id"], "user": r["user"], "video_id": v, "filename": r["filename"],
                          "recorded_on": r["recorded_on"], "corrected": n, "windows": total[v],
                          "ratio": n / total[v], "created_at": r["created_at"]})
    dense.sort(key=newest, reverse=True)

    # 보호자별 지표: 보고 기간, 보고 수, 고친 구간 수, 번복 구간 수와 비율, 수정이 몰린 영상 수
    users = {}
    for r in rows:
        u = users.setdefault(r["user"], {"user": r["user"], "reports": 0, "windows": set(), "flips": 0, "dense": 0,
                                         "first": r["created_at"], "last": r["created_at"]})
        u["reports"] += 1
        u["windows"].add((r["video_id"], r["idx"]))
        u["first"], u["last"] = min(u["first"], r["created_at"]), max(u["last"], r["created_at"])
    for f in flip:
        users[f["user"]]["flips"] += 1
    for d in dense:
        users[d["user"]]["dense"] += 1
    by_user = []
    for u in users.values():
        if u["flips"] or u["dense"]:
            n = len(u.pop("windows"))
            by_user.append({**u, "windows": n, "flip_rate": u["flips"] / n})
    by_user.sort(key=lambda u: (-(u["flips"] + u["dense"]), -u["flip_rate"]))
    return {
        "corrections": len(rows),
        "simulated": any(r["video_id"] in sim for r in rows),
        "pairs": sorted([{"predicted": CLASSES[a], "corrected": CLASSES[b], "count": v["count"], "users": len(v["users"])}
                         for (a, b), v in pairs.items()], key=lambda x: -x["count"]),
        "model_error": model_error,
        "user_error": {
            "summary": {
                "reporters": len(users), "flagged_users": len(by_user),
                "flip_users": len({f["user"] for f in flip}), "dense_users": len({d["user"] for d in dense}),
                "first": min((r["created_at"] for r in rows), default=None),
                "last": max((r["created_at"] for r in rows), default=None),
            },
            "by_user": by_user,
            "flip": flip,
            "dense_videos": dense,
        },
    }


# ── 평균·날짜 비교·특이점 ──────────────────────────────────────────────
# 평균은 날마다의 1시간당 횟수를 다시 평균 내지 않고, 기간의 시간·횟수를 합쳐 다시 나눈다(분석 시간이 긴 날이 더 반영된다).
NAMES = {b["code"]: b["name"] for b in json.loads((config.ROOT / "backend" / "app" / "behaviors.json").read_text(encoding="utf-8"))}
SPIKE, DROP, MIN_RATE = 1.5, 0.5, 1.0   # 급증·급감 배수, 비교할 최소 평균(1시간당 횟수)
STREAK, STREAK_RATIO = 3, 1.2           # 지속: 3일 연속 30일 평균의 1.2배 이상
ACTIVE_GAP = 0.10                       # 활동량 급변: 움직임 시간 비율 차이 10%p
MIN_DAY_SEC = 600                       # 분석 10분 미만인 날은 특이점을 판단하지 않는다
MIN_EVENTS = 5                          # 급증은 그날 5회 이상, 급감은 평균대로라면 5회 이상 나왔어야 할 때만 본다
MIN_EXCESS = 3                          # 급증은 평균대로 나올 횟수보다 3회 이상 많아야 한다(짧은 날의 우연한 차이를 거른다)
MAX_INSIGHTS = 4


_CACHE = {}  # (DB 파일, 사용자, 날짜) → (날짜 도장, 그날 요약). 1년치 칸을 매번 다시 읽지 않는다


def _days(user, first: date, last: date):
    """날짜 문자열 → 그날 칸 요약. 기록이 없는 날은 빠진다. 바뀐 날만 다시 계산한다."""
    src = str(config.DB_PATH)
    stamps = db.day_stamps(user, first.isoformat(), last.isoformat())
    for key in [k for k in db.DIRTY if k[0] == user]:
        db.DIRTY.discard(key)
        _CACHE.pop((src, *key), None)
    stale = sorted(d for d, s in stamps.items() if _CACHE.get((src, user, d), (None,))[0] != s)
    if stale:
        by = defaultdict(list)
        for r in db.windows_by_day(user, stale[0], stale[-1]):
            by[r["day"]].append(r)
        for d in stale:
            _CACHE[(src, user, d)] = (stamps[d], summarize(by[d]))
    return {d: _CACHE[(src, user, d)][1] for d in stamps}


def pool(summaries):
    """여러 날 요약을 시간·횟수를 합쳐 한 요약으로 만든다."""
    n = len(CLASSES)
    sec, cnt = [0.0] * n, [0] * n
    analyzed = hold = away = missing = 0.0
    for s in summaries:
        analyzed += s["analyzed_sec"]
        hold += s["hold_sec"]
        away += s["away_sec"]
        missing += s["missing_sec"]
        for i, b in enumerate(s["behaviors"]):
            sec[i] += b["sec"]
            cnt[i] += b["count"]
    hours = analyzed / 3600
    rest = sum(sec[i] for i, c in enumerate(CLASSES) if c in REST)
    return {
        "days": len(summaries), "analyzed_sec": analyzed, "away_sec": away, "missing_sec": missing, "hold_sec": hold,
        "rest_ratio": rest / analyzed if analyzed else None,
        "active_ratio": (analyzed - hold - rest) / analyzed if analyzed else None,
        "behaviors": [{"code": c, "sec": sec[i], "count": cnt[i], "share": sec[i] / analyzed if analyzed else None,
                       "per_hour": cnt[i] / hours if hours else None} for i, c in enumerate(CLASSES)],
    }


def _range(days, first: date, last: date):
    out, d = [], first
    while d <= last:
        if d.isoformat() in days:
            out.append(days[d.isoformat()])
        d += timedelta(days=1)
    return out


def daily(user, first: date, last: date):
    """기간의 날짜별 요약(기록이 없는 날도 빈 요약으로 넣는다)."""
    days = _days(user, first, last)
    out, d = [], first
    while d <= last:
        out.append({"date": d.isoformat(), **pool([days[d.isoformat()]] if d.isoformat() in days else [])})
        d += timedelta(days=1)
    return out


def average(user, end: date):
    """일 평균(기준일까지 30일), 올해 월별 평균, 올해 전체 평균."""
    jan1 = end.replace(month=1, day=1)
    first = min(jan1, end - timedelta(days=29))
    days = _days(user, first, end)
    series = []
    d = end - timedelta(days=29)
    while d <= end:
        series.append({"date": d.isoformat(), **pool([days[d.isoformat()]] if d.isoformat() in days else [])})
        d += timedelta(days=1)
    months = []
    for m in range(1, end.month + 1):
        a = end.replace(month=m, day=1)
        b = min(end, (a.replace(month=m + 1) if m < 12 else a.replace(year=a.year + 1, month=1)) - timedelta(days=1))
        months.append({"month": a.strftime("%Y-%m"), **pool(_range(days, a, b))})
    return {"end": end.isoformat(), "series": series,
            "day30": pool(_range(days, end - timedelta(days=29), end)),
            "months": months, "year": pool(_range(days, jan1, end)),
            "simulated": db.has_simulated(user, first.isoformat(), end.isoformat())}


def _ga(word):
    """받침에 맞는 주격 조사(몸 긁기가, 앉기가 / 꼬리 내림이)."""
    code = ord(word[-1]) - 0xAC00
    return word + ("이" if 0 <= code <= 11171 and code % 28 else "가")


def _rate(s, i):
    return s["behaviors"][i]["per_hour"]


def insights(days, day: date, base30):
    """기획서의 세 규칙으로 특이점을 고른다. 진단하지 않고 관찰한 변화만 쓴다."""
    s = days.get(day.isoformat())
    if s is None or s["analyzed_sec"] < MIN_DAY_SEC:
        return []
    cur = pool([s])
    week = pool(_range(days, day - timedelta(days=7), day - timedelta(days=1)))
    out = []
    hours = cur["analyzed_sec"] / 3600
    if week["analyzed_sec"] >= MIN_DAY_SEC:
        for i, c in enumerate(CLASSES):
            r, avg = _rate(cur, i), _rate(week, i)
            if avg is None or avg < MIN_RATE or r is None:
                continue
            n = cur["behaviors"][i]["count"]
            if r >= avg * SPIKE and n >= MIN_EVENTS and n - avg * hours >= MIN_EXCESS:
                out.append({"rule": "spike", "code": c, "ratio": r / avg, "text": f"{_ga(NAMES[c])} 직전 7일 평균보다 많았어요. "
                            f"1시간당 {r:.1f}회로 평균 {avg:.1f}회의 {r / avg:.1f}배예요. 평소와 다른 점이 있었는지 살펴보세요."})
            elif r <= avg * DROP and avg * hours >= MIN_EVENTS:
                out.append({"rule": "drop", "code": c, "text": f"{_ga(NAMES[c])} 직전 7일 평균보다 적었어요. "
                            f"1시간당 {r:.1f}회로 평균 {avg:.1f}회의 절반 이하예요."})
    out.sort(key=lambda x: -x.get("ratio", 0))
    recent = [days.get((day - timedelta(days=k)).isoformat()) for k in range(STREAK)]
    if base30["analyzed_sec"] and all(x is not None and x["analyzed_sec"] >= MIN_DAY_SEC for x in recent):
        for i, c in enumerate(CLASSES):
            avg = _rate(base30, i)
            if avg and avg >= MIN_RATE and all(_rate(pool([x]), i) >= avg * STREAK_RATIO for x in recent):
                out.append({"rule": "streak", "code": c, "text": f"{_ga(NAMES[c])} {STREAK}일 연속 30일 평균보다 많았어요. "
                            "며칠째 이어지고 있으니 지켜봐 주세요."})
    if base30["active_ratio"] is not None and cur["active_ratio"] is not None:
        gap = cur["active_ratio"] - base30["active_ratio"]
        if abs(gap) >= ACTIVE_GAP:
            out.append({"rule": "activity", "code": None, "text": f"움직인 시간 비율이 30일 평균보다 {abs(gap) * 100:.0f}%p "
                        f"{'높았어요. 평소보다 활발한 하루였어요' if gap > 0 else '낮았어요. 평소보다 조용한 하루였어요'}."})
    return out[:MAX_INSIGHTS]


def day_compare(user, day: date):
    """선택한 날과 평균(직전 30일, 그 달, 올해)을 비교하고 특이점을 요약한다. 평균에는 선택한 날을 넣지 않는다."""
    jan1 = day.replace(month=1, day=1)
    first = min(jan1, day - timedelta(days=30))
    days = _days(user, first, day)
    prev = day - timedelta(days=1)
    base30 = pool(_range(days, day - timedelta(days=30), prev))
    return {
        "date": day.isoformat(),
        "day": pool([days[day.isoformat()]] if day.isoformat() in days else []),
        "day30": base30,
        "month": pool(_range(days, day.replace(day=1), prev)),
        "year": pool(_range(days, jan1, prev)),
        "insights": insights(days, day, base30),
        "simulated": db.has_simulated(user, first.isoformat(), day.isoformat()),
    }
