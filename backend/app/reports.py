"""하루·주간·월간 요약과 기간 비교, 관리자 수정 집계."""
from collections import Counter, defaultdict
from datetime import date, timedelta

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
                     **summarize(db.windows_between(user, a.isoformat(), b.isoformat()))}
    for c, p in zip(out["current"]["behaviors"], out["previous"]["behaviors"]):
        c["change"] = (c["per_hour"] - p["per_hour"]) / p["per_hour"] if c["per_hour"] is not None and p["per_hour"] else None
    return out


def admin_summary():
    """모델 오류 후보와 사용자 입력 오류 후보를 나눠 집계한다."""
    rows = db.corrections()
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
    return {
        "corrections": len(rows),
        "pairs": sorted([{"predicted": CLASSES[a], "corrected": CLASSES[b], "count": v["count"], "users": len(v["users"])}
                         for (a, b), v in pairs.items()], key=lambda x: -x["count"]),
        "model_error": [r for r in last.values() if r["prob"] is not None and r["prob"] >= config.HIGH_PROB
                        and r["corrected"] is not None and r["corrected"] != r["predicted"]],
        "user_error": {
            "flip": [{"video_id": v, "idx": i, "history": h} for (v, i), h in by_window.items() if len(set(h)) > 1],
            "dense_videos": [{"video_id": v, "corrected": n, "windows": total.get(v, 0)} for v, n in per_video.items()
                             if total.get(v) and n / total[v] >= 0.5],
        },
    }
