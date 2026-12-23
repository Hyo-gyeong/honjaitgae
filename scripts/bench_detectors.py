"""반려견 검출기 벤치마크: 정확도(Precision·Recall·mAP), 속도, CPU·RAM, 장시간 안정성.

같은 표본과 같은 PC(CPU)에서 검출기를 하나씩 별도 프로세스로 잰다(RAM 측정이 섞이지 않게).
반려견은 '동물 박스 전체'로 본다: dog·cat·teddy bear·sheep·bear·horse·cow 중 무엇으로 나와도
같은 하나의 클래스로 묶고, 클래스 구분 없는 NMS(IoU 0.5)를 모든 검출기에 똑같이 적용한다.

사용 (저장소 루트):
  python -I scripts/bench_detectors.py sample "<원본 폴더>"      # 조정 세트 표본 1,300장 만들기
  python -I scripts/bench_detectors.py accuracy --det ssdlite      # 정확도·속도·자원
  python -I scripts/bench_detectors.py soak --det ssdlite --minutes 10   # 5fps 연속 실행
  python -I scripts/bench_detectors.py report                      # 표 만들기
출력: outputs/detectors/bench/
"""
import argparse
import io
import json
import os
import pickle
import re
import threading
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import psutil
import torch

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / "models" / "detectors"
SAMPLE = ROOT / "data" / "detector_bench" / "sample.pkl"  # AI Hub 이미지가 들어 있어 data/에 둔다(git 제외)
OUT = ROOT / "outputs" / "detectors" / "bench"
IMG_RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_\d+\.jpg$", re.I)
ANIMALS = ["dog", "cat", "teddy bear", "sheep", "bear", "horse", "cow"]
CONF = 0.25          # 서비스에서 '검출'로 인정하는 점수
NMS_IOU = 0.5
MAX_DET = 100
DETS = {"ssdlite": "SSDLite320 (MobileNetV3)", "yolo640": "YOLO11n 640", "yolo320": "YOLO11n 320",
        "onnx320": "YOLO11n ONNX 320"}


# ---------- 표본 ----------
def make_sample(root, per_class=50):
    """조정 세트에서 클래스당 영상 per_class개, 영상마다 1/3·2/3 지점 프레임 2장."""
    tune = pd.read_csv(ROOT / "data" / "splits" / "tune.csv")
    items = []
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
                for k in (len(frames) // 3, len(frames) * 2 // 3):
                    row = frames.iloc[k]
                    raw = z.read(names[(v, int(row["frame"]))])
                    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    h, w = img.shape[:2]
                    gt = [row["x"] * w, row["y"] * h, (row["x"] + row["w"]) * w, (row["y"] + row["h"]) * h]
                    items.append({"cls": cls, "video": v, "frame": int(row["frame"]), "jpeg": raw, "gt": gt,
                                  "size": [w, h], "bright": float(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).mean())})
        print(cls, len(items), flush=True)
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_bytes(pickle.dumps(items))
    print(f"표본 {len(items)}장 → {SAMPLE}")


def load_images():
    items = pickle.loads(SAMPLE.read_bytes())
    imgs = [cv2.imdecode(np.frombuffer(it["jpeg"], np.uint8), cv2.IMREAD_COLOR) for it in items]  # BGR
    return items, imgs


# ---------- 검출기: BGR 이미지 → (boxes N×4 xyxy, scores N) ----------
def agnostic_nms(boxes, scores):
    import torchvision
    if len(scores) == 0:
        return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
    keep = torchvision.ops.nms(torch.as_tensor(boxes, dtype=torch.float32),
                               torch.as_tensor(scores, dtype=torch.float32), NMS_IOU)[:MAX_DET].numpy()
    return np.asarray(boxes)[keep], np.asarray(scores)[keep]


def build(name):
    run = _build(name)
    torch.set_num_threads(psutil.cpu_count(logical=False))  # ultralytics가 바꾼 값을 물리 코어 수로 되돌린다
    return run


def _build(name):
    if name == "ssdlite":
        import torchvision.models.detection as D
        torch.hub.set_dir(str(WEIGHTS / "torch"))
        w = D.SSDLite320_MobileNet_V3_Large_Weights.DEFAULT
        net = D.ssdlite320_mobilenet_v3_large(weights=w).eval()
        ids = torch.tensor([w.meta["categories"].index(c) for c in ANIMALS])

        @torch.inference_mode()
        def run(img):
            x = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float() / 255
            r = net([x])[0]
            k = torch.isin(r["labels"], ids)
            return agnostic_nms(r["boxes"][k].numpy(), r["scores"][k].numpy())
        return run

    from ultralytics import YOLO, settings
    settings.update({"sync": False})  # 사용 통계 전송 끔
    size = 640 if name == "yolo640" else 320
    model = YOLO(str(WEIGHTS / ("yolo11n.onnx" if name == "onnx320" else "yolo11n.pt")), task="detect")
    ids = [k for k, v in model.names.items() if v in ANIMALS]

    def run(img):
        r = model.predict(img, imgsz=size, conf=0.001, iou=NMS_IOU, classes=ids, agnostic_nms=True,
                          max_det=MAX_DET, verbose=False, device="cpu")[0]
        return agnostic_nms(r.boxes.xyxy.numpy(), r.boxes.conf.numpy())
    return run


# ---------- 자원 측정 ----------
class Monitor:
    """0.1초마다 RSS를 재고, 구간별 CPU 사용률(PC 전체 대비 %)을 계산한다."""

    def __init__(self):
        self.p, self.peak, self._stop = psutil.Process(), 0, threading.Event()
        self.t = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        while not self._stop.is_set():
            self.peak = max(self.peak, self.p.memory_info().rss)
            time.sleep(0.1)

    def __enter__(self):
        self.cpu0, self.wall0 = sum(self.p.cpu_times()[:2]), time.perf_counter()
        self.t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        self.t.join()
        self.cpu = (sum(self.p.cpu_times()[:2]) - self.cpu0) / (time.perf_counter() - self.wall0) / psutil.cpu_count() * 100


def mb(x):
    return round(x / 2**20, 1)


# ---------- 실행 ----------
def accuracy(name):
    items, imgs = load_images()
    rss0 = psutil.Process().memory_info().rss  # 이미지를 올린 뒤, 모델을 올리기 전
    run = build(name)
    for img in imgs[:10]:  # 준비 실행은 측정에서 뺀다
        run(img)
    rss_model = psutil.Process().memory_info().rss
    dets, lat = [], []
    with Monitor() as mon:
        for img in imgs:
            t = time.perf_counter()
            b, s = run(img)
            lat.append((time.perf_counter() - t) * 1000)
            dets.append({"boxes": np.round(b, 1).tolist(), "scores": np.round(s, 4).tolist()})
    lat = np.array(lat)
    res = {"detector": DETS[name], "images": len(imgs), "threads": torch.get_num_threads(),
           "latency_ms": {"mean": round(lat.mean(), 1), "p50": round(np.percentile(lat, 50), 1),
                          "p95": round(np.percentile(lat, 95), 1), "max": round(lat.max(), 1)},
           "fps": round(1000 / lat.mean(), 2), "cpu_percent_of_pc": round(mon.cpu, 1),
           "ram_model_mb": mb(rss_model - rss0), "ram_peak_extra_mb": mb(mon.peak - rss0), "dets": dets}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"acc_{name}.json").write_text(json.dumps(res), encoding="utf-8")
    print(name, {k: v for k, v in res.items() if k != "dets"})


def soak(name, minutes, fps=5):
    """서비스와 같은 5fps로 연속 실행하며 10초마다 RSS·CPU를 기록한다."""
    imgs = load_images()[1][:100]  # 표본 전체를 올리면 RSS가 이미지 메모리로 가려진다
    run = build(name)
    for img in imgs[:10]:
        run(img)
    p, period, end = psutil.Process(), 1 / fps, time.perf_counter() + minutes * 60
    log, lat, late, errors, i = [], [], 0, 0, 0
    cpu0, t0 = sum(p.cpu_times()[:2]), time.perf_counter()
    nxt = t0
    while time.perf_counter() < end:
        t = time.perf_counter()
        try:
            run(imgs[i % len(imgs)])
        except Exception as e:  # 장시간 실행 중 오류 횟수를 센다
            errors += 1
            print("오류", e)
        d = time.perf_counter() - t
        lat.append(d * 1000)
        late += d > period
        i += 1
        if t - t0 >= 10:
            c = sum(p.cpu_times()[:2])
            log.append({"sec": round(time.perf_counter() - (end - minutes * 60)), "rss_mb": mb(p.memory_info().rss),
                        "cpu_percent_of_pc": round((c - cpu0) / (t - t0) / psutil.cpu_count() * 100, 1)})
            cpu0, t0 = c, t
        nxt += period
        time.sleep(max(0.0, nxt - time.perf_counter()))
        nxt = max(nxt, time.perf_counter() - period)  # 늦어진 만큼 몰아서 돌리지 않는다
    lat = np.array(lat)
    rss = [r["rss_mb"] for r in log]
    res = {"detector": DETS[name], "minutes": minutes, "target_fps": fps, "frames": i,
           "achieved_fps": round(i / (minutes * 60), 2), "late_frames": int(late), "errors": errors,
           "latency_ms": {"p50": round(np.percentile(lat, 50), 1), "p95": round(np.percentile(lat, 95), 1),
                          "max": round(lat.max(), 1)},
           "rss_first_mb": rss[0], "rss_last_mb": rss[-1], "rss_max_mb": max(rss),
           "cpu_mean_percent_of_pc": round(float(np.mean([r["cpu_percent_of_pc"] for r in log])), 1), "log": log}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"soak_{name}.json").write_text(json.dumps(res), encoding="utf-8")
    print(name, {k: v for k, v in res.items() if k != "log"})


# ---------- 채점 ----------
def iou(b, g):
    b = np.asarray(b, np.float64).reshape(-1, 4)
    ix = np.clip(np.minimum(b[:, 2], g[2]) - np.maximum(b[:, 0], g[0]), 0, None)
    iy = np.clip(np.minimum(b[:, 3], g[3]) - np.maximum(b[:, 1], g[1]), 0, None)
    inter = ix * iy
    return inter / ((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) + (g[2] - g[0]) * (g[3] - g[1]) - inter)


def match(dets, gts, thr):
    """영상마다 정답 1개. 점수 순으로 처음 IoU≥thr인 박스만 TP, 나머지는 FP."""
    scores, tps = [], []
    for d, g in zip(dets, gts):
        hit = False
        for s, v in zip(d["scores"], iou(d["boxes"], g) if d["scores"] else []):
            tp = (not hit) and v >= thr
            hit |= tp
            scores.append(s)
            tps.append(tp)
    return np.array(scores), np.array(tps, bool)


def ap(dets, gts, thr):
    """COCO 방식 101점 보간 AP."""
    s, tp = match(dets, gts, thr)
    if len(s) == 0:
        return 0.0
    o = np.argsort(-s, kind="stable")
    tp = tp[o]
    rec = np.cumsum(tp) / len(gts)
    prec = np.cumsum(tp) / np.arange(1, len(tp) + 1)
    prec = np.maximum.accumulate(prec[::-1])[::-1]
    return float(np.mean([prec[rec >= r].max() if (rec >= r).any() else 0 for r in np.linspace(0, 1, 101)]))


def pr_at(dets, gts, conf=CONF, thr=0.5):
    s, tp = match(dets, gts, thr)
    k = s >= conf
    n = int(k.sum())
    return (float(tp[k].sum() / n) if n else 0.0), float(tp[k].sum() / len(gts))


def report():
    items = pickle.loads(SAMPLE.read_bytes())
    gts = [it["gt"] for it in items]
    area = np.array([(g[2] - g[0]) * (g[3] - g[1]) / (it["size"][0] * it["size"][1]) for g, it in zip(gts, items)])
    bright = np.array([it["bright"] for it in items])
    edge = np.array([min(g[0], g[1], it["size"][0] - g[2], it["size"][1] - g[3]) <= 0.01 * min(it["size"])
                     for g, it in zip(gts, items)])
    subsets = {"전체": np.ones(len(items), bool),
               f"원거리(박스 면적 하위 25%, ≤{np.percentile(area, 25):.1%})": area <= np.percentile(area, 25),
               f"저조도(평균 밝기 하위 25%, ≤{np.percentile(bright, 25):.0f}/255)": bright <= np.percentile(bright, 25),
               "화면 가장자리에 잘림": edge}
    summary = {"images": len(items), "subset_sizes": {k: int(v.sum()) for k, v in subsets.items()}, "detectors": {}}
    for name in DETS:
        f = OUT / f"acc_{name}.json"
        if not f.exists():
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        d = r.pop("dets")
        out = dict(r)
        p, rc = pr_at(d, gts)
        out.update(precision=round(p, 3), recall=round(rc, 3), map50=round(ap(d, gts, 0.5), 3),
                   map50_95=round(float(np.mean([ap(d, gts, t) for t in np.arange(0.5, 0.96, 0.05)])), 3))
        out["subsets"] = {}
        for k, m in subsets.items():
            dd, gg = [x for x, y in zip(d, m) if y], [x for x, y in zip(gts, m) if y]
            out["subsets"][k] = {"recall": round(pr_at(dd, gg)[1], 3), "map50": round(ap(dd, gg, 0.5), 3)}
        sf = OUT / f"soak_{name}.json"
        if sf.exists():
            s = json.loads(sf.read_text(encoding="utf-8"))
            s.pop("log")
            out["soak"] = s
        summary["detectors"][name] = out
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("cmd", choices=["sample", "accuracy", "soak", "report"])
    ap_.add_argument("root", nargs="?")
    ap_.add_argument("--det", choices=list(DETS))
    ap_.add_argument("--minutes", type=float, default=10)
    a = ap_.parse_args()
    if a.cmd == "sample":
        make_sample(a.root)
    elif a.cmd == "accuracy":
        accuracy(a.det)
    elif a.cmd == "soak":
        soak(a.det, a.minutes)
    else:
        report()


if __name__ == "__main__":
    main()
