"""검출기만 바꿔 행동 분류 결과를 비교한다(분류기 a_reg 고정, CPU).

대상: 검출기 벤치마크와 같은 조정 세트 650영상(클래스당 50, data/detector_bench/sample.pkl의 영상 목록).
영상마다 AI Hub 원천 이미지 전부(영상당 13~14장, 학습과 같은 5fps 간격)를 순서대로 쓴다.
판정: 검출된 프레임의 크롭 확률을 평균해 영상당 행동 하나. 검출 프레임이 없으면 '미검출',
평균 확률 최고값이 0.4(서비스 HONJA_HOLD 기본값) 미만이면 '판단 보류'. 둘 다 예측 없음으로 보고,
Macro F1 분모에 넣어 해당 정답 클래스의 누락으로 센다.
시간: 영상마다 JPEG 디코딩 시작부터 영상 판정까지(검출·크롭·분류 포함). zip 읽기는 제외, MP4 디코딩은 해당 없음.

사용(저장소 루트, .venv): python scripts/eval_detector_behavior.py "<원본 폴더>" --det service|dog|dog010|yolox
  (dog = YOLO11n dog만·0.25, dog010 = YOLO11n dog만·0.10)
결과: outputs/detectors/behavior/<det>.json
"""
import argparse
import json
import os
import pickle
import re
import sys
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import psutil
import torch
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import config, detector, inference  # noqa: E402
from src.data.dataset import CLASSES  # noqa: E402

OUT = ROOT / "outputs" / "detectors" / "behavior"
IMG_RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_\d+\.jpg$", re.I)
THREADS = psutil.cpu_count(logical=False)
# 2026-12-23 이전 서비스 설정(동물 7종, 0.25). 서비스 코드는 dog만·0.10으로 바뀌었으므로 비교 재현용으로 따로 둔다
OLD_ANIMALS, OLD_SCORE = ["dog", "cat", "teddy bear", "sheep", "bear", "horse", "cow"], 0.25
DOG_YOLO, DOG_YOLOX = 16, 16  # COCO 80클래스 순서의 dog


def ort_session(path):
    so = ort.SessionOptions()
    so.intra_op_num_threads, so.inter_op_num_threads = THREADS, 1
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


def make_detector(kind):
    """BGR 프레임 → (x, y, w, h) 또는 None. 필터한 클래스 점수가 가장 높은 박스 하나(서비스와 같은 방식)."""
    if kind in ("service", "dog", "dog010"):
        import ast
        sess = ort_session(config.DETECTOR_WEIGHTS)
        names = ast.literal_eval(sess.get_modelmeta().custom_metadata_map["names"])
        ids = np.array([k for k, v in names.items() if v in OLD_ANIMALS]) if kind == "service" else np.array([DOG_YOLO])
        thr = 0.10 if kind == "dog010" else OLD_SCORE  # service·dog는 0.25

        def run(frame):
            x, r, left, top = detector._letterbox(frame)
            out = sess.run(None, {"images": x})[0][0]
            s = out[4:][ids].max(0)
            i = int(s.argmax())
            if s[i] < thr:
                return None
            cx, cy, bw, bh = out[:4, i]
            h, w = frame.shape[:2]
            x1, y1 = np.clip((cx - bw / 2 - left) / r, 0, w), np.clip((cy - bh / 2 - top) / r, 0, h)
            x2, y2 = np.clip((cx + bw / 2 - left) / r, 0, w), np.clip((cy + bh / 2 - top) / r, 0, h)
            return float(x1), float(y1), float(x2 - x1), float(y2 - y1)
        return run

    sess, S, thr = ort_session(ROOT / "models" / "detectors" / "yolox_nano.onnx"), 416, 0.10
    grids, strides = [], []
    for st in (8, 16, 32):
        xv, yv = np.meshgrid(np.arange(S // st), np.arange(S // st))
        grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
        strides.append(np.full((grids[-1].shape[0], 1), st))
    grids, strides = np.concatenate(grids), np.concatenate(strides)

    def run(frame):
        h, w = frame.shape[:2]
        r = min(S / h, S / w)
        pad = np.full((S, S, 3), 114, np.uint8)
        pad[:int(h * r), :int(w * r)] = cv2.resize(frame, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
        o = sess.run(None, {"images": np.ascontiguousarray(pad.transpose(2, 0, 1)[None], dtype=np.float32)})[0][0]
        s = o[:, 4] * o[:, 5 + DOG_YOLOX]
        i = int(s.argmax())
        if s[i] < thr:
            return None
        cx, cy = (o[i, :2] + grids[i]) * strides[i]
        bw, bh = np.exp(o[i, 2:4]) * strides[i]
        x1, y1 = np.clip((cx - bw / 2) / r, 0, w), np.clip((cy - bh / 2) / r, 0, h)
        x2, y2 = np.clip((cx + bw / 2) / r, 0, w), np.clip((cy + bh / 2) / r, 0, h)
        return float(x1), float(y1), float(x2 - x1), float(y2 - y1)
    return run


def videos_by_class():
    items = pickle.loads((ROOT / "data" / "detector_bench" / "sample.pkl").read_bytes())
    out = {}
    for it in items:
        out.setdefault(it["cls"], [])
        if it["video"] not in out[it["cls"]]:
            out[it["cls"]].append(it["video"])
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("root")
    a.add_argument("--det", choices=["service", "dog", "dog010", "yolox"], required=True)
    a = a.parse_args()
    torch.set_num_threads(THREADS)
    det, net = make_detector(a.det), inference.model()
    rows, total_frames, missed_frames, elapsed = [], 0, 0, 0.0
    for cls, videos in videos_by_class().items():
        with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            frames = {}
            for name in z.namelist():
                m = IMG_RE.search(name)
                if m and m[1] in videos:
                    frames.setdefault(m[1], []).append((int(m[2]), name))
            for v in videos:
                raws = [z.read(n) for _, n in sorted(frames[v])]  # zip 읽기는 시간에서 뺀다
                t0 = time.perf_counter()
                crops = []
                for raw in raws:
                    frame = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    box = det(frame)
                    if box is not None and box[2] > 1 and box[3] > 1:
                        crops.append(inference.crop(frame, box))
                if crops:
                    with torch.inference_mode():
                        p = net(torch.stack(crops)).softmax(1).numpy().mean(0)
                    k = int(p.argmax())
                    status, pred, prob = ("hold" if p[k] < config.HOLD_THRESHOLD else "ok"), k, float(p[k])
                else:
                    status, pred, prob = "missing", None, None
                elapsed += time.perf_counter() - t0
                total_frames += len(raws)
                missed_frames += len(raws) - len(crops)
                rows.append({"video": v, "cls": cls, "frames": len(raws), "detected": len(crops),
                             "status": status, "pred": pred, "prob": prob})
        print(cls, len(rows), flush=True)
    y = [CLASSES.index(r["cls"]) for r in rows]
    yp = [r["pred"] if r["status"] == "ok" else -1 for r in rows]  # 예측 없음 = 누락
    labels = list(range(len(CLASSES)))
    res = {
        "detector": a.det, "videos": len(rows), "frames": total_frames, "threads": THREADS,
        "macro_f1_all": round(f1_score(y, yp, labels=labels, average="macro", zero_division=0), 4),
        "accuracy_all": round(float(np.mean(np.array(y) == np.array(yp))), 4),
        "frame_missing_rate": round(missed_frames / total_frames, 4),
        "video_missing_rate": round(sum(r["status"] == "missing" for r in rows) / len(rows), 4),
        "video_hold_rate": round(sum(r["status"] == "hold" for r in rows) / len(rows), 4),
        "time_total_s": round(elapsed, 1), "time_per_frame_ms": round(elapsed / total_frames * 1000, 1),
        "rows": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{a.det}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print({k: v for k, v in res.items() if k != "rows"})


if __name__ == "__main__":
    main()
