"""반려견 검출기 비교: AI Hub 정답 박스와 얼마나 겹치는지, CPU에서 얼마나 빠른지 잰다.

조정 세트(학습에 쓰지 않은 그룹)에서 클래스마다 영상 N개, 영상마다 가운데 프레임 1장을 쓴다.
검출 결과 중 대상 클래스 박스의 가장 높은 점수 하나를 정답 박스와 비교한다.
--target dog은 개만, animal은 개로 잘못 부르기 쉬운 동물(고양이·곰 인형 등)까지 반려견으로 본다.

사용: python -I scripts/compare_detectors.py "<원본 폴더>" [--per-class 10] [--target dog|animal]
출력: outputs/detectors/result_<target>.json, 콘솔 표
"""
import argparse
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / "models" / "detectors"
IMG_RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_\d+\.jpg$", re.I)
SCORE = 0.25  # 이 점수 이상인 박스만 검출로 본다
ANIMALS = ["dog", "cat", "teddy bear", "sheep", "bear", "horse", "cow"]
TARGET = ["dog"]


def sample(root, per_class):
    """(클래스, 영상, 이미지 바이트, 정답 박스 x1y1x2y2 픽셀) 목록."""
    tune = pd.read_csv(ROOT / "data" / "splits" / "tune.csv")
    out = []
    for cls, df in tune.groupby("cls"):
        videos = df["video"].sample(per_class, random_state=0).tolist()
        idx = pd.read_csv(ROOT / "data" / "crops" / f"Training_{cls}.csv")
        with zipfile.ZipFile(os.path.join(root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            names = {}
            for name in z.namelist():
                m = IMG_RE.search(name)
                if m and m[1] in videos:
                    names[(m[1], int(m[2]))] = name
            for v in videos:
                frames = idx[idx["video"] == v].sort_values("frame")
                row = frames.iloc[len(frames) // 2]  # 가운데 프레임
                raw = z.read(names[(v, int(row["frame"]))])
                w, h = Image.open(io.BytesIO(raw)).size
                box = (row["x"] * w, row["y"] * h, (row["x"] + row["w"]) * w, (row["y"] + row["h"]) * h)
                out.append((cls, v, raw, box))
    return out


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def yolo(name):
    from ultralytics import YOLO, settings
    settings.update({"sync": False})  # 사용 통계 전송 끔
    model = YOLO(str(WEIGHTS / f"{name}.pt"))
    dog = [k for k, v in model.names.items() if v in TARGET]

    def run(img):
        r = model.predict(img, conf=SCORE, classes=dog, verbose=False, device="cpu")[0]
        if len(r.boxes) == 0:
            return None
        i = int(r.boxes.conf.argmax())
        return r.boxes.xyxy[i].tolist()
    return run


def tv(name):
    import torchvision.models.detection as D
    from torchvision.transforms.functional import to_tensor
    build = {"frcnn_mobilenet": (D.fasterrcnn_mobilenet_v3_large_fpn, D.FasterRCNN_MobileNet_V3_Large_FPN_Weights),
             "ssdlite": (D.ssdlite320_mobilenet_v3_large, D.SSDLite320_MobileNet_V3_Large_Weights)}[name]
    weights = build[1].DEFAULT
    model = build[0](weights=weights).eval()
    dog = torch.tensor([weights.meta["categories"].index(c) for c in TARGET])

    @torch.inference_mode()
    def run(img):
        r = model([to_tensor(img)])[0]
        keep = torch.isin(r["labels"], dog) & (r["scores"] >= SCORE)
        if not keep.any():
            return None
        i = int(r["scores"][keep].argmax())
        return r["boxes"][keep][i].tolist()
    return run


DETECTORS = {"YOLO11n": lambda: yolo("yolo11n"), "YOLO11s": lambda: yolo("yolo11s"),
             "torchvision Faster R-CNN MobileNetV3": lambda: tv("frcnn_mobilenet"),
             "torchvision SSDlite320": lambda: tv("ssdlite")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--per-class", type=int, default=10)
    ap.add_argument("--target", choices=["dog", "animal"], default="dog")
    a = ap.parse_args()
    global TARGET
    TARGET = ANIMALS if a.target == "animal" else ["dog"]
    torch.set_num_threads(os.cpu_count())
    os.environ.setdefault("TORCH_HOME", str(WEIGHTS / "torch"))
    WEIGHTS.mkdir(parents=True, exist_ok=True)
    os.chdir(WEIGHTS)  # ultralytics가 가중치를 이 폴더에 내려받는다

    data = sample(a.root, a.per_class)
    imgs = [Image.open(io.BytesIO(raw)).convert("RGB") for _, _, raw, _ in data]
    print(f"표본 {len(data)}장 (클래스당 {a.per_class}영상, 영상당 1장), 대상 {TARGET}", flush=True)

    result = {}
    for name, make in DETECTORS.items():
        run = make()
        run(imgs[0])  # 첫 호출의 준비 시간은 빼고 잰다
        ious, t0 = [], time.perf_counter()
        for img, (_, _, _, gt) in zip(imgs, data):
            box = run(img)
            ious.append(0.0 if box is None else iou(box, gt))
        ms = (time.perf_counter() - t0) / len(imgs) * 1000
        ious = np.array(ious)
        result[name] = {"found": float((ious > 0).mean()), "iou_0_5": float((ious >= 0.5).mean()),
                        "mean_iou": float(ious.mean()), "ms_per_image": round(ms, 1)}
        r = result[name]
        print(f"{name:40s} 검출 {r['found']:.1%}  IoU≥0.5 {r['iou_0_5']:.1%}  평균 IoU {r['mean_iou']:.3f}  {ms:.0f}ms/장",
              flush=True)

    out = ROOT / "outputs" / "detectors"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"result_{a.target}.json").write_text(json.dumps({"samples": len(data), "score_threshold": SCORE, "target": TARGET, "result": result},
                                                ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
