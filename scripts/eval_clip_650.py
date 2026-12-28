"""영상 모델(모델 C)과 ResNet18 a_reg를 같은 650영상·같은 클립으로 비교한다(로컬 CPU).

- 박스: 현재 서비스 검출(YOLO11n dog만·0.10) 결과(outputs/behavior_analysis/frames.pkl).
- 클립: src/data/clips.py 규칙(5fps 연속 8장, 4장 간격, 빠진 박스 1장까지 보간).
- 같은 크롭(inference.crop, 224px)에서 a_reg는 224 그대로, 모델 C는 112로 줄여 넣는다.
- 공통 영상(클립 있음): a_reg 클립 프레임 평균 vs 모델 C 클립 평균.
- 650영상 전체: 클립이 없는 영상은 판정 불가(오답). 기준은 현재 서비스(a_reg 전체 프레임 평균).
- 보류 기준 0.4.

사용(저장소 루트, .venv): python scripts/eval_clip_650.py "<원본 폴더>" --model models/c_r21d/final.pt [--limit 10] [--out outputs/clip_eval]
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
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import inference  # noqa: E402
from src.data.clips import make_clips  # noqa: E402
from src.data.dataset import CLASSES, CLIP_MEAN, CLIP_SIZE, CLIP_STD  # noqa: E402
from src.models.nets import ClipNet  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
HOLD, THREADS = 0.4, 4
L = list(range(len(CLASSES)))
FOCUS = ["TURN", "BODYSHAKE", "HEADING", "TAILING"]
IMNET = (torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1), torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1))


def score(y, probs, name):
    yp = np.array([-1 if p is None or p.max() < HOLD else int(p.argmax()) for p in probs])
    has = np.array([p is not None for p in probs])
    cor, dec = yp == y, yp >= 0
    r = {"n": len(y), "correct": int(cor.sum()), "wrong": int((dec & ~cor).sum()), "hold": int((has & ~dec).sum()),
         "undecidable": int((~has).sum()), "acc": float(cor.mean()),
         "macro_f1": float(f1_score(y, yp, labels=L, average="macro", zero_division=0)),
         "focus": {c: int((cor & (y == CLASSES.index(c))).sum()) for c in FOCUS}}
    print(f"{name:30s} n={r['n']:3d} 정답 {r['correct']:3d} 오답 {r['wrong']:3d} 보류 {r['hold']:3d} "
          f"판정불가 {r['undecidable']:3d} | 정답률 {r['acc']:.3f} MacroF1 {r['macro_f1']:.3f} | "
          + " ".join(f"{c} {v}" for c, v in r["focus"].items()))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--model", required=True)
    ap.add_argument("--limit", type=int, help="점검용: 클래스당 영상 수")
    ap.add_argument("--out", default=str(ROOT / "outputs" / "clip_eval"))
    a = ap.parse_args()
    torch.set_num_threads(THREADS)
    areg = inference.model()
    net = ClipNet(len(CLASSES), pretrained=False)
    net.load_state_dict(torch.load(a.model, map_location="cpu", weights_only=True))
    net.eval()

    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    V = collections.defaultdict(dict)
    for f in F:
        V[(f["cls"], f["video"])][f["frame"]] = f
    keys = list(V)
    if a.limit:
        keys = [k for c in CLASSES for k in [k for k in keys if k[0] == c][:a.limit]]
    rows, t0 = {}, time.perf_counter()
    for cls in CLASSES:
        ks = [k for k in keys if k[0] == cls]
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
                clips = make_clips(boxes, ts)
                crops, p_areg, p_clip = {}, {}, []
                with torch.inference_mode():
                    for c in clips:
                        for n, b in c:
                            if n not in crops:
                                img = cv2.imdecode(np.frombuffer(z.read(names[(k[1], n)][0]), np.uint8), cv2.IMREAD_COLOR)
                                crops[n] = inference.crop(img, b)
                                p_areg[n] = areg(crops[n][None]).softmax(1)[0].numpy()
                        x = torch.stack([crops[n] for n, _ in c], 1) * IMNET[1][:, None] + IMNET[0][:, None]  # 0~1로 되돌림
                        x = torch.nn.functional.interpolate(x, size=(CLIP_SIZE, CLIP_SIZE), mode="bilinear", antialias=True)
                        x = (x - CLIP_MEAN) / CLIP_STD
                        p_clip.append(net(x[None]).softmax(1)[0].numpy())
                allp = [fr[n]["p_yolo"] for n in sorted(fr) if fr[n]["p_yolo"] is not None]
                rows[k] = {"n_clips": len(clips), "areg_all": np.mean(allp, 0) if allp else None,
                           "areg_clip": np.mean([p_areg[n] for n in sorted(p_areg)], 0) if clips else None,
                           "clip": np.mean(p_clip, 0) if clips else None,
                           "interp": sum(fr[n]["p_yolo"] is None for c in clips for n, _ in c)}
        print(cls, len(rows), f"{time.perf_counter() - t0:.0f}s", flush=True)

    y = np.array([CLASSES.index(c) for c, _ in keys])
    has = np.array([rows[k]["n_clips"] > 0 for k in keys])
    print(f"영상 {len(keys)}, 클립 있는 영상 {has.sum()}, 보간을 쓴 클립 프레임 {sum(r['interp'] for r in rows.values())}")
    res = {"common": {}, "all": {}}
    print("[공통 영상]")
    kc = [k for k, h in zip(keys, has) if h]
    res["common"]["areg_clip"] = score(y[has], [rows[k]["areg_clip"] for k in kc], "a_reg 같은 클립")
    res["common"]["clip"] = score(y[has], [rows[k]["clip"] for k in kc], "모델 C")
    print(f"[전체 {len(keys)}영상]")
    res["all"]["areg_service"] = score(y, [rows[k]["areg_all"] for k in keys], "a_reg 전체 프레임(현재 서비스)")
    res["all"]["clip"] = score(y, [rows[k]["clip"] for k in keys], "모델 C(클립 없으면 판정불가)")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = Path(a.model).parent.name + (f"_limit{a.limit}" if a.limit else "")
    (out / f"{tag}.pkl").write_bytes(pickle.dumps({"rows": rows, "summary": res, "model": a.model}))
    print("saved", out / f"{tag}.pkl")


if __name__ == "__main__":
    main()
