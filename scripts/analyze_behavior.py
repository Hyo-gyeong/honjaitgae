"""행동 분류 실패 원인 분석: 같은 프레임에서 YOLO 크롭과 정답 박스 크롭을 같은 a_reg에 넣어 비교한다(CPU).

대상: 검출기 비교와 같은 조정 세트 650영상, 영상마다 AI Hub 원천 이미지 전부.
프레임마다 저장: 정답 박스, 현재 서비스 검출(YOLO11n dog만·0.10) 박스, 두 크롭의 13종 확률.
크롭은 서비스와 같다(inference.crop: 정사각형 1.2배, 224px). 정답 박스는 data/crops/Training_<클래스>.csv.

사용(저장소 루트, .venv): python scripts/analyze_behavior.py run "<원본 폴더>"
결과: outputs/behavior_analysis/frames.pkl
"""
import os
import pickle
import sys
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from backend.app import detector, inference  # noqa: E402
from eval_detector_behavior import IMG_RE, THREADS, videos_by_class  # noqa: E402

OUT = ROOT / "outputs" / "behavior_analysis"


def main(root):
    torch.set_num_threads(THREADS)
    assert detector.TARGET == ["dog"] and detector.SCORE == 0.10
    net = inference.model()
    rows, t0 = [], time.perf_counter()
    for cls, videos in videos_by_class().items():
        gt = pd.read_csv(ROOT / "data" / "crops" / f"Training_{cls}.csv")
        gt = {(r.video, int(r.frame)): (r.x, r.y, r.w, r.h) for r in gt.itertuples()}
        with zipfile.ZipFile(os.path.join(root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            frames = {}
            for name in z.namelist():
                m = IMG_RE.search(name)
                if m and m[1] in videos:
                    frames.setdefault(m[1], []).append((int(m[2]), name))
            for v in videos:
                for n, name in sorted(frames[v]):
                    img = cv2.imdecode(np.frombuffer(z.read(name), np.uint8), cv2.IMREAD_COLOR)
                    h, w = img.shape[:2]
                    g = gt.get((v, n))
                    gbox = None if g is None else (g[0] * w, g[1] * h, g[2] * w, g[3] * h)
                    ybox = detector._yolo(img)
                    crops = [inference.crop(img, b) for b in (gbox, ybox) if b is not None and b[2] > 1 and b[3] > 1]
                    with torch.inference_mode():
                        p = net(torch.stack(crops)).softmax(1).numpy() if crops else []
                    k = 0
                    pg = py = None
                    if gbox is not None and gbox[2] > 1 and gbox[3] > 1:
                        pg, k = p[0], 1
                    if ybox is not None and ybox[2] > 1 and ybox[3] > 1:
                        py = p[k]
                    rows.append({"cls": cls, "video": v, "frame": n, "size": (w, h), "gt": gbox, "yolo": ybox,
                                 "p_gt": pg, "p_yolo": py})
            print(cls, len(rows), f"{time.perf_counter() - t0:.0f}s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "frames.pkl").write_bytes(pickle.dumps(rows))


if __name__ == "__main__":
    assert sys.argv[1] == "run"
    main(sys.argv[2])
