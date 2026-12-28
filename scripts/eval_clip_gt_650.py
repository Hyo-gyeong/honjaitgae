"""정답 박스 클립으로 모델 C를 평가하고, 프레임 순서 대조군을 함께 잰다(로컬 CPU, 650 조정 영상).

- gt      : AI Hub 정답 박스로 만든 클립(clips.py 규칙, 4장 간격). 모든 라벨 프레임에 박스가 있어 보간이 없다.
- gt_same : YOLO 클립이 있던 영상에서, 같은 클립 프레임에 박스만 정답 박스로 바꾼 것(검출 박스 영향만 분리).
- shuffle : gt 클립의 8장 순서를 고정 시드로 섞은 것.
- repeat  : gt 클립의 가운데(4번째) 프레임을 8번 반복한 것(움직임 정보 없음).
a_reg 비교값은 frames.pkl의 p_gt(정답 박스 크롭의 a_reg 확률)를 쓴다.
결과: outputs/clip_eval/c_r21d_gt.pkl

사용(저장소 루트, .venv): python scripts/eval_clip_gt_650.py "<원본 폴더>" --model models/c_r21d/final.pt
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
from backend.app import inference  # noqa: E402
from scripts.eval_clip_650 import IMNET, THREADS  # noqa: E402
from src.data.clips import make_clips  # noqa: E402
from src.data.dataset import CLASSES, CLIP_MEAN, CLIP_SIZE, CLIP_STD  # noqa: E402
from src.models.nets import ClipNet  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)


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
    V = collections.defaultdict(dict)
    for f in F:
        V[(f["cls"], f["video"])][f["frame"]] = f
    rng = np.random.default_rng(0)
    perm = rng.permutation(8)
    while (perm == np.arange(8)).all():
        perm = rng.permutation(8)

    def run(clip_x):
        with torch.inference_mode():
            return net(clip_x[None]).softmax(1)[0].numpy()

    rows, t0 = {}, time.perf_counter()
    for cls in CLASSES:
        ks = [k for k in V if k[0] == cls]
        with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            names = {}
            for n in z.namelist():
                m = RE.search(n)
                if m and (cls, m[1]) in V:
                    names[(m[1], int(m[2]))] = (n, int(m[3]))
            for k in ks:
                fr = V[k]
                ts = {n: names[(k[1], n)][1] for n in fr}
                yolo = {n: fr[n]["yolo"] if fr[n]["p_yolo"] is not None else None for n in fr}
                gt_clips = make_clips({n: fr[n]["gt"] for n in fr}, ts)
                same = [[n for n, _ in c] for c in make_clips(yolo, ts)]
                need = {n for c in gt_clips for n, _ in c} | {n for c in same for n in c}
                x = {}
                for n in need:
                    img = cv2.imdecode(np.frombuffer(z.read(names[(k[1], n)][0]), np.uint8), cv2.IMREAD_COLOR)
                    t = inference.crop(img, fr[n]["gt"]) * IMNET[1] + IMNET[0]
                    t = torch.nn.functional.interpolate(t[None], size=(CLIP_SIZE, CLIP_SIZE), mode="bilinear", antialias=True)[0]
                    x[n] = (t - CLIP_MEAN[:, 0]) / CLIP_STD[:, 0]
                r = {"gt": [], "shuffle": [], "repeat": [], "gt_same": []}
                for c in gt_clips:
                    nums = [n for n, _ in c]
                    clip = torch.stack([x[n] for n in nums], 1)
                    r["gt"].append(run(clip))
                    r["shuffle"].append(run(clip[:, perm]))
                    r["repeat"].append(run(torch.stack([x[nums[3]]] * 8, 1)))
                for nums in same:
                    r["gt_same"].append(run(torch.stack([x[n] for n in nums], 1)))
                rows[k] = {v: (np.mean(p, 0) if p else None) for v, p in r.items()}
                rows[k]["n_gt"] = len(gt_clips)
                rows[k]["areg_gt_all"] = np.mean([fr[n]["p_gt"] for n in sorted(fr)], 0)
                cf = sorted({n for c in gt_clips for n, _ in c})
                rows[k]["areg_gt_clip"] = np.mean([fr[n]["p_gt"] for n in cf], 0) if cf else None
        print(cls, len(rows), f"{time.perf_counter() - t0:.0f}s", flush=True)
    out = ROOT / "outputs" / "clip_eval" / "c_r21d_gt.pkl"
    out.write_bytes(pickle.dumps({"rows": rows, "perm": perm.tolist(), "sec": time.perf_counter() - t0}))
    print("saved", out)


if __name__ == "__main__":
    main()
