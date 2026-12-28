"""클립 조건 개선과 모델 C + a_reg 대체(fallback) 비교(로컬 CPU, 650 조정 영상).

재사용: outputs/clip_eval/c_r21d.pkl(기존 조건 클립 결과와 a_reg 전체 프레임 확률), frames.pkl(박스).
기존 조건으로 클립이 생긴 영상은 결과가 그대로이고, 클립이 없던 영상에만 아래 단계를 차례로 적용한다.
  s1  : 같은 규칙, 8장 창을 1장 간격으로 찾는다.
  low : s1 + 빠진 프레임에 dog 점수 t 이상(0.10 미만) 박스가 있고, 같은 창의 검출 박스(0.10 이상) 중
        가장 가까운 프레임의 박스와 IoU 0.3 이상이면 그 박스를 쓴다(화면에 개가 있다는 근거).
대체: 유효 클립이 없으면 검출된 프레임의 a_reg 평균, 검출된 프레임도 없으면 판정 불가.
잘못된 박스: 보완한 박스(보간·낮은 점수)가 정답 박스와 IoU 0.5 미만.

사용(저장소 루트, .venv): python scripts/eval_fallback_650.py "<원본 폴더>" --model models/c_r21d/final.pt
"""
import argparse
import collections
import os
import pickle
import re
import sys
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import detector, inference  # noqa: E402
from scripts.eval_clip_650 import FOCUS, HOLD, IMNET, THREADS, score  # noqa: E402
from src.data.clips import LEN, MIN_IOU, iou, runs  # noqa: E402
from src.data.dataset import CLASSES, CLIP_MEAN, CLIP_SIZE, CLIP_STD  # noqa: E402
from src.models.nets import ClipNet  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
LOWS = (0.05, 0.03)


def yolo_raw(frame):
    """점수 기준 없이 dog 최고 점수와 그 박스."""
    sess, ids = detector._load()
    x, r, left, top = detector._letterbox(frame)
    out = sess.run(None, {"images": x})[0][0]
    s = out[4:][ids].max(0)
    i = int(s.argmax())
    cx, cy, bw, bh = out[:4, i]
    h, w = frame.shape[:2]
    x1, y1 = np.clip((cx - bw / 2 - left) / r, 0, w), np.clip((cy - bh / 2 - top) / r, 0, h)
    x2, y2 = np.clip((cx + bw / 2 - left) / r, 0, w), np.clip((cy + bh / 2 - top) / r, 0, h)
    return float(s[i]), (float(x1), float(y1), float(x2 - x1), float(y2 - y1))


def clips_s1(boxes, ts, low=None, t=None):
    """1장 간격 창. 반환: [([(프레임, 박스)]*8, 보완한 프레임 목록)]"""
    out = []
    for run in runs(boxes, ts):
        for s in range(len(run) - LEN + 1):
            nums = run[s:s + LEN]
            bs = [boxes[n] for n in nums]
            filled = []
            if t is not None:
                det = [i for i, b in enumerate(bs) if b is not None]
                for i, b in enumerate(bs):
                    if b is None and det and low[nums[i]][0] >= t:
                        j = min(det, key=lambda d: abs(d - i))
                        if iou(low[nums[i]][1], bs[j]) >= MIN_IOU:
                            bs[i] = low[nums[i]][1]
                            filled.append(nums[i])
            miss = [i for i, b in enumerate(bs) if b is None]
            if len(miss) > 1:
                continue
            if miss:
                i = miss[0]
                if i in (0, LEN - 1) or iou(bs[i - 1], bs[i + 1]) < MIN_IOU:
                    continue
                bs[i] = tuple((p + q) / 2 for p, q in zip(bs[i - 1], bs[i + 1]))
                filled.append(nums[i])
            out.append((list(zip(nums, bs)), filled))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--model", required=True)
    a = ap.parse_args()
    torch.set_num_threads(THREADS)
    net = ClipNet(len(CLASSES), pretrained=False)
    net.load_state_dict(torch.load(a.model, map_location="cpu", weights_only=True))
    net.eval()
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    R = pickle.loads((ROOT / "outputs" / "clip_eval" / "c_r21d.pkl").read_bytes())["rows"]
    V = collections.defaultdict(dict)
    for f in F:
        V[(f["cls"], f["video"])][f["frame"]] = f
    keys = list(R)
    fail = [k for k in keys if R[k]["n_clips"] == 0]
    steps = ["s1"] + [f"low{t}" for t in LOWS]
    new = {s: {} for s in steps}   # 단계별, 실패 영상의 (클립 확률 평균, 클립 수, 보완 프레임, 잘못된 보완)
    t0, n_clip_run = time.perf_counter(), 0
    for cls in CLASSES:
        ks = [k for k in fail if k[0] == cls]
        if not ks:
            continue
        with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            names = {}
            for n in z.namelist():
                m = RE.search(n)
                if m and (cls, m[1]) in V:
                    names[(m[1], int(m[2]))] = (n, int(m[3]))
            for k in ks:
                fr = V[k]
                ts = {n: names[(k[1], n)][1] for n in fr}
                boxes = {n: fr[n]["yolo"] if fr[n]["p_yolo"] is not None else None for n in fr}
                imgs = {n: cv2.imdecode(np.frombuffer(z.read(names[(k[1], n)][0]), np.uint8), cv2.IMREAD_COLOR) for n in fr}
                low = {n: yolo_raw(imgs[n]) for n in fr if boxes[n] is None}
                cache = {}
                for s in steps:
                    t = None if s == "s1" else float(s[3:])
                    cl = clips_s1(boxes, ts, low, t)
                    ps, filled, bad = [], set(), set()
                    for c, fl in cl:
                        key = tuple((n, tuple(round(v, 1) for v in b)) for n, b in c)
                        if key not in cache:
                            with torch.inference_mode():
                                x = torch.stack([inference.crop(imgs[n], b) for n, b in c], 1)
                                x = x * IMNET[1][:, None] + IMNET[0][:, None]
                                x = torch.nn.functional.interpolate(x, size=(CLIP_SIZE, CLIP_SIZE), mode="bilinear", antialias=True)
                                cache[key] = net(((x - CLIP_MEAN) / CLIP_STD)[None]).softmax(1)[0].numpy()
                            n_clip_run += 1
                        ps.append(cache[key])
                        bd = dict(c)
                        for n in fl:
                            filled.add(n)
                            if iou(bd[n], fr[n]["gt"]) < 0.5:
                                bad.add(n)
                    new[s][k] = (np.mean(ps, 0) if ps else None, len(cl), len(filled), len(bad))
        print(cls, f"{time.perf_counter() - t0:.0f}s", flush=True)
    sec = time.perf_counter() - t0
    y = np.array([CLASSES.index(c) for c, _ in keys])

    def preds(step, fallback):
        out = []
        for k in keys:
            p = R[k]["clip"]
            if p is None and step:
                p = new[step][k][0]
            if p is None and fallback:
                p = R[k]["areg_all"]
            out.append(p)
        return out

    def clip_ok(step):
        return sum(R[k]["n_clips"] > 0 or bool(step and new[step][k][1] > 0) for k in keys)

    res = {}
    print(f"실패 영상 {len(fail)} 처리 {sec:.0f}s, 새로 돌린 클립 {n_clip_run}")
    print(f"기존 조건 보간 프레임 {sum(R[k]['interp'] for k in keys)}(잘못된 박스는 아래 표 참고)")
    rows = [("A a_reg 단독(현재 서비스)", [R[k]["areg_all"] for k in keys], None),
            ("B 모델 C 단독(기존 조건)", preds(None, False), None),
            ("C 모델 C + a_reg(기존 조건)", preds(None, True), None)]
    for s in steps:
        rows.append((f"D 모델 C + a_reg({s})", preds(s, True), s))
    for name, ps, s in rows:
        r = score(y, ps, name)
        r["recall"] = {c: r["focus"][c] / int((y == CLASSES.index(c)).sum()) for c in FOCUS}
        if not name.startswith("A"):
            r["clip_ok"] = clip_ok(s)
            r["filled"] = sum(new[s][k][2] for k in fail) if s else 0
            r["bad"] = sum(new[s][k][3] for k in fail) if s else 0
            print(f"{'':30s} 클립 성공 {r['clip_ok']}/{len(keys)}, 실패 영상에서 보완한 프레임 {r['filled']}, 그중 정답 IoU<0.5 {r['bad']}")
        res[name] = r
    od = ROOT / "outputs" / "clip_fail"
    od.mkdir(parents=True, exist_ok=True)
    (od / "fallback.pkl").write_bytes(pickle.dumps({"new": new, "summary": res, "sec": sec, "hold": HOLD}))
    print("saved", od / "fallback.pkl")


if __name__ == "__main__":
    main()
