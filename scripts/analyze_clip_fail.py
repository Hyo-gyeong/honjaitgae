"""모델 C 클립을 만들지 못한 영상의 원인 분석(로컬 CPU).

입력: outputs/behavior_analysis/frames.pkl(정답 박스·서비스 검출 박스), outputs/clip_eval/c_r21d.pkl(클립 수),
원천 zip의 파일 이름(프레임 번호·타임스탬프)과 이미지.
- 빠진 프레임마다 YOLO를 점수 기준 없이 다시 돌려 dog 최고 점수와 그 박스가 정답 박스와 겹치는 정도를 잰다.
- 원인은 위에서부터 처음 해당하는 하나로 정한다.
결과: outputs/clip_fail/analysis.pkl, 표본 이미지는 --sheet 폴더.

사용(저장소 루트, .venv): python scripts/analyze_clip_fail.py "<원본 폴더>" [--sheet <폴더>]
"""
import argparse
import collections
import os
import pickle
import re
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import detector  # noqa: E402
from src.data.clips import LEN, iou, make_clips, runs  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
EDGE = 0.01  # 정답 박스가 화면 가장자리 1% 안에 닿으면 '화면 밖으로 걸침'


def yolo_raw(frame):
    """점수 기준 없이 dog 최고 점수와 그 박스."""
    sess, ids = detector._load()
    x, r, left, top = detector._letterbox(frame)
    out = sess.run(None, {"images": x})[0][0]
    s = out[4:][ids].max(0)
    i = int(s.argmax())
    cx, cy, bw, bh = out[:4, i]
    return float(s[i]), ((cx - bw / 2 - left) / r, (cy - bh / 2 - top) / r, bw / r, bh / r)


def windows(run_list):
    """모든 연속 8장 창(1장 간격)."""
    return [r[s:s + LEN] for r in run_list for s in range(len(r) - LEN + 1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sheet", help="원인별 표본 이미지를 저장할 폴더")
    a = ap.parse_args()
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    R = pickle.loads((ROOT / "outputs" / "clip_eval" / "c_r21d.pkl").read_bytes())["rows"]
    V = collections.defaultdict(dict)
    for f in F:
        V[(f["cls"], f["video"])][f["frame"]] = f
    fail = [k for k in V if R[k]["n_clips"] == 0]
    out = {}
    for cls in sorted({k[0] for k in V}):
        ks = [k for k in V if k[0] == cls]
        with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            names = collections.defaultdict(dict)
            for n in z.namelist():
                m = RE.search(n)
                if m and (cls, m[1]) in V:
                    names[m[1]][int(m[2])] = (n, int(m[3]))
            for k in ks:
                fr, raw = V[k], names[k[1]]
                ts_raw = {n: t for n, (_, t) in raw.items()}
                ts = {n: ts_raw[n] for n in fr}
                boxes = {n: fr[n]["yolo"] if fr[n]["p_yolo"] is not None else None for n in fr}
                det = {n: (fr[n]["yolo"] is not None and iou(fr[n]["yolo"], fr[n]["gt"]) >= 0.5) for n in fr
                       if fr[n]["yolo"] is not None}
                row = {"n_raw": len(raw), "n_lab": len(fr), "run_raw": max(map(len, runs(ts_raw, ts_raw))),
                       "run_lab": max(map(len, runs(fr, ts))), "wrong_box": sum(not v for v in det.values()),
                       "n_det": len(det)}
                if k in fail:
                    miss = {}
                    for n in fr:
                        if boxes[n] is None:
                            img = cv2.imdecode(np.frombuffer(z.read(raw[n][0]), np.uint8), cv2.IMREAD_COLOR)
                            s, b = yolo_raw(img)
                            g, (W, H) = fr[n]["gt"], fr[n]["size"]
                            edge = g[0] <= EDGE * W or g[1] <= EDGE * H or g[0] + g[2] >= (1 - EDGE) * W or g[1] + g[3] >= (1 - EDGE) * H
                            miss[n] = {"score": s, "iou_gt": iou(b, g), "edge": edge, "area": g[2] * g[3] / (W * H)}
                    best = None  # 창 안 빠진 박스가 가장 적은 창
                    for w in windows(runs(fr, ts)):
                        m = [i for i, n in enumerate(w) if boxes[n] is None]
                        if best is None or len(m) < len(best[1]):
                            best = (w, m)
                    row.update(miss=miss, best=best, clips_s1=0)
                    if best:
                        # 같은 규칙으로 1장 간격 창만 허용했을 때 클립이 생기는지
                        row["clips_s1"] = sum(len(make_clips({n: boxes[n] for n in w}, {n: ts[n] for n in w})) for w in windows(runs(fr, ts)))
                    row["cause"] = cause(row, boxes)
                out[k] = row
        print(cls, flush=True)
    od = ROOT / "outputs" / "clip_fail"
    od.mkdir(parents=True, exist_ok=True)
    (od / "analysis.pkl").write_bytes(pickle.dumps(out))
    report(out, fail)
    if a.sheet:
        sheets(a.root, out, V, fail, Path(a.sheet))


def cause(r, boxes):
    if r["run_raw"] < LEN:
        return "원본 연속 프레임 부족·끊김"
    if r["run_lab"] < LEN:
        return "원본은 있으나 정답 라벨 없는 프레임"
    if r["clips_s1"]:
        return "다른 연속 구간(1장 간격)에 유효 클립"
    w, m = r["best"]
    if len(m) == 1:
        return "빠진 1장이 창 끝" if m[0] in (0, LEN - 1) else "빠진 1장, 앞뒤 IoU<0.3"
    return "창마다 2장 이상 빠짐"


def report(out, fail):
    c = collections.Counter(out[k]["cause"] for k in fail)
    print(f"실패 영상 {len(fail)}")
    for k, v in c.most_common():
        print(f"  {k}: {v}")
    ms = [m for k in fail for m in out[k].get("miss", {}).values()]
    print(f"빠진 프레임 {len(ms)}: 가장자리 걸침 {sum(m['edge'] for m in ms)}")
    for t in (0.05, 0.03, 0.01):
        print(f"  dog 점수 {t:.2f}~0.10, 정답 IoU>=0.5: {sum(t <= m['score'] < 0.10 and m['iou_gt'] >= 0.5 for m in ms)}"
              f" / IoU<0.5: {sum(t <= m['score'] < 0.10 and m['iou_gt'] < 0.5 for m in ms)}")
    det = sum(r["n_det"] for r in out.values())
    print(f"650영상 검출 박스 {det} 중 정답 IoU<0.5 {sum(r['wrong_box'] for r in out.values())}")


def sheets(root, out, V, fail, d):
    d.mkdir(parents=True, exist_ok=True)
    by = collections.defaultdict(list)
    for k in fail:
        by[out[k]["cause"]].append(k)
    rng = np.random.default_rng(0)
    for ci, (c, ks) in enumerate(sorted(by.items())):
        pick = [ks[i] for i in rng.choice(len(ks), min(6, len(ks)), replace=False)]
        tiles = []
        for k in pick:
            with zipfile.ZipFile(os.path.join(root, "Training", "DOG", f"[원천]{k[0]}.zip")) as z:
                nm = {int(m[2]): n for n in z.namelist() if (m := RE.search(n)) and m[1] == k[1]}
                row = []
                for n in sorted(V[k])[-8:]:
                    img = cv2.imdecode(np.frombuffer(z.read(nm[n]), np.uint8), cv2.IMREAD_COLOR)
                    f = V[k][n]
                    x, y, w, h = map(int, f["gt"])
                    cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 0), 8)
                    if f["yolo"] is not None:
                        x, y, w, h = map(int, f["yolo"])
                        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 0, 255), 8)
                    else:
                        cv2.putText(img, "MISS", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 4, (0, 0, 255), 10)
                    row.append(cv2.resize(img, (200, 200)))
                row += [np.zeros((200, 200, 3), np.uint8)] * (8 - len(row))
                tiles.append(np.hstack(row))
        cv2.imwrite(str(d / f"cause{ci}.jpg"), np.vstack(tiles))
        print(f"cause{ci}.jpg = {c}: {[k[1] for k in pick]}")


if __name__ == "__main__":
    main()
