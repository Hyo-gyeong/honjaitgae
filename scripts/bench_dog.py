"""반려견 검출기 재평가: dog 클래스만 정답으로 인정한다.

기존 bench_detectors.py는 동물 7종을 한 클래스로 묶어 채점했다. 이 스크립트는 같은 표본(조정 세트 1,300장)에서
- 검출기 출력의 클래스를 모두 기록하고(dog를 다른 클래스로 착각한 사례 분석용),
- dog 박스만으로 Precision·Recall·F1·mAP50·mAP50-95를 계산한다.
측정 조건 통일: 두 검출기 모두 4스레드(물리 코어 수), 점수 0.001 이상 후보에 클래스별 NMS(IoU 0.5), 최대 100개.

사용(저장소 루트, .venv):
  python scripts/bench_dog.py run --det ssdlite|onnx320
  python scripts/bench_dog.py report
결과: outputs/detectors/bench_dog/ (기존 outputs/detectors/bench/는 건드리지 않는다)
"""
import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import psutil
import torch
import torchvision

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from bench_detectors import WEIGHTS, Monitor, ap, iou, load_images, match, mb  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "detectors" / "bench_dog"
THREADS = psutil.cpu_count(logical=False)
NMS_IOU, MAX_DET, PRE_CONF = 0.5, 100, 0.001
NAMES = {"ssdlite": "SSDLite320 (torch)", "ssdlite_onnx": "SSDLite320 ONNX", "onnx320": "YOLO11n ONNX 320", "yolox416": "YOLOX-Nano ONNX 416"}
GROUPS = {"dog": "dog", "cat": "cat", "teddy bear": "teddy bear"}  # 나머지는 'other'


def class_nms(boxes, scores, labels):
    if len(scores) == 0:
        return boxes, scores, labels
    keep = torchvision.ops.batched_nms(torch.as_tensor(boxes, dtype=torch.float32),
                                       torch.as_tensor(scores, dtype=torch.float32),
                                       torch.as_tensor(labels), NMS_IOU)[:MAX_DET].numpy()
    return boxes[keep], scores[keep], labels[keep]


def build(name):
    """BGR 이미지 → (boxes xyxy, scores, 클래스 이름 리스트)"""
    torch.set_num_threads(THREADS)
    if name == "ssdlite":
        import torchvision.models.detection as D
        torch.hub.set_dir(str(WEIGHTS / "torch"))
        w = D.SSDLite320_MobileNet_V3_Large_Weights.DEFAULT
        net = D.ssdlite320_mobilenet_v3_large(weights=w).eval()
        cats = w.meta["categories"]

        @torch.inference_mode()
        def run(img):
            x = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float() / 255
            r = net([x])[0]
            b, s, lab = class_nms(r["boxes"].numpy(), r["scores"].numpy(), r["labels"].numpy())
            return b, s, [cats[i] for i in lab]
        return run

    import ast
    import onnxruntime as ort
    from backend.app.detector import _letterbox
    so = ort.SessionOptions()
    so.intra_op_num_threads, so.inter_op_num_threads = THREADS, 1
    if name == "yolox416":
        # 공식 demo/ONNXRuntime 방식: BGR 그대로, 왼쪽 위 배치·114 채움, 정규화 없음, 점수 = obj × cls
        from torchvision.models.detection import SSDLite320_MobileNet_V3_Large_Weights as W
        coco80 = [c for c in W.DEFAULT.meta["categories"] if c not in ("__background__", "N/A")]
        sess = ort.InferenceSession(str(WEIGHTS / "yolox_nano.onnx"), so, providers=["CPUExecutionProvider"])
        S = 416
        grids, strides = [], []
        for st in (8, 16, 32):
            xv, yv = np.meshgrid(np.arange(S // st), np.arange(S // st))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((grids[-1].shape[0], 1), st))
        grids, strides = np.concatenate(grids), np.concatenate(strides)

        def run_x(img):
            h, w = img.shape[:2]
            r = min(S / h, S / w)
            pad = np.full((S, S, 3), 114, np.uint8)
            pad[:int(h * r), :int(w * r)] = cv2.resize(img, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
            x = np.ascontiguousarray(pad.transpose(2, 0, 1)[None], dtype=np.float32)
            o = sess.run(None, {"images": x})[0][0]
            xy = (o[:, :2] + grids) * strides
            wh = np.exp(o[:, 2:4]) * strides
            sc = o[:, 4:5] * o[:, 5:]
            cls, s = sc.argmax(1), sc.max(1)
            k = s >= PRE_CONF
            b = np.concatenate([xy - wh / 2, xy + wh / 2], 1)[k] / r
            b[:, [0, 2]] = b[:, [0, 2]].clip(0, w)
            b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
            b, s, lab = class_nms(b.astype(np.float32), s[k], cls[k])
            return b, s, [coco80[int(i)] for i in lab]
        return run_x
    if name == "ssdlite_onnx":
        # torch 2.16 TorchScript 방식(dynamo=False)으로 변환, 입력 320×320 고정(SSDLite도 내부에서 320으로 늘려 씀)
        import torchvision.models.detection as D
        cats = D.SSDLite320_MobileNet_V3_Large_Weights.DEFAULT.meta["categories"]
        sess = ort.InferenceSession(str(WEIGHTS / "ssdlite320.onnx"), so, providers=["CPUExecutionProvider"])

        def run_s(img):
            h, w = img.shape[:2]
            x = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (320, 320)).transpose(2, 0, 1)[None].astype(np.float32) / 255
            b, s, lab = sess.run(None, {"images": np.ascontiguousarray(x)})
            b = b * np.array([w / 320, h / 320, w / 320, h / 320], np.float32)
            b, s, lab = class_nms(b, s, lab)
            return b, s, [cats[i] for i in lab]
        return run_s
    sess = ort.InferenceSession(str(WEIGHTS / "yolo11n.onnx"), so, providers=["CPUExecutionProvider"])
    names = ast.literal_eval(sess.get_modelmeta().custom_metadata_map["names"])

    def run(img):
        x, r, left, top = _letterbox(img)
        out = sess.run(None, {"images": x})[0][0]  # (84, N)
        cls = out[4:].argmax(0)
        s = out[4:].max(0)
        k = s >= PRE_CONF
        cx, cy, bw, bh = out[:4, k]
        h, w = img.shape[:2]
        b = np.stack([(cx - bw / 2 - left) / r, (cy - bh / 2 - top) / r,
                      (cx + bw / 2 - left) / r, (cy + bh / 2 - top) / r], 1)
        b[:, [0, 2]] = b[:, [0, 2]].clip(0, w)
        b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
        b, s, lab = class_nms(b, s[k], cls[k])
        return b, s, [names[int(i)] for i in lab]
    return run


def run_det(name):
    items, imgs = load_images()
    rss0 = psutil.Process().memory_info().rss
    run = build(name)
    for img in imgs[:10]:  # 준비 실행 제외
        run(img)
    dets, lat = [], []
    with Monitor() as mon:
        for img in imgs:
            t = time.perf_counter()
            b, s, lab = run(img)
            lat.append((time.perf_counter() - t) * 1000)
            dets.append({"boxes": np.round(b, 1).tolist(), "scores": np.round(s, 4).tolist(), "labels": lab})
    lat = np.array(lat)
    res = {"detector": NAMES[name], "threads": THREADS, "images": len(imgs),
           "latency_ms": {"mean": round(lat.mean(), 1), "p95": round(np.percentile(lat, 95), 1)},
           "cpu_percent_of_pc": round(mon.cpu, 1), "ram_peak_extra_mb": mb(mon.peak - rss0), "dets": dets}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"dets_{name}.json").write_text(json.dumps(res), encoding="utf-8")
    print(name, {k: v for k, v in res.items() if k != "dets"})


def only(dets, cls="dog"):
    return [{"boxes": [b for b, lab in zip(d["boxes"], d["labels"]) if lab == cls],
             "scores": [s for s, lab in zip(d["scores"], d["labels"]) if lab == cls]} for d in dets]


def prf(dets, gts, conf):
    s, tp = match(dets, gts, 0.5)
    k = s >= conf
    n, t = int(k.sum()), int(tp[k].sum())
    p, r = (t / n if n else 0.0), t / len(gts)
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def metrics(dets, gts, conf):
    p, r, f = prf(dets, gts, conf)
    return {"P": round(p, 3), "R": round(r, 3), "F1": round(f, 3), "mAP50": round(ap(dets, gts, 0.5), 3),
            "mAP50_95": round(float(np.mean([ap(dets, gts, t) for t in np.arange(0.5, 0.96, 0.05)])), 3)}


def report():
    items, _ = load_images()
    gts = [it["gt"] for it in items]
    area = np.array([(g[2] - g[0]) * (g[3] - g[1]) / (it["size"][0] * it["size"][1]) for g, it in zip(gts, items)])
    bright = np.array([it["bright"] for it in items])
    edge = np.array([g[0] <= 2 or g[1] <= 2 or g[2] >= it["size"][0] - 2 or g[3] >= it["size"][1] - 2
                     for g, it in zip(gts, items)])
    subsets = {"far(area<=p25)": area <= np.percentile(area, 25), "dark(bright<=p25)": bright <= np.percentile(bright, 25),
               "edge_cut": edge}
    summary = {}
    for name in NAMES:
        f = OUT / f"dets_{name}.json"
        if not f.exists():
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        dog = only(r["dets"])
        # 운영 점수 기준: 조정 표본에서 F1이 가장 높은 값(0.05 간격)
        grid = np.round(np.arange(0.05, 0.81, 0.05), 2)
        f1s = [prf(dog, gts, c)[2] for c in grid]
        best = float(grid[int(np.argmax(f1s))])
        # dog 정답 박스와 IoU≥0.5로 겹친 가장 높은 점수 박스의 클래스(점수 ≥ best)
        conf_tbl = {"dog": 0, "cat": 0, "teddy bear": 0, "other": 0, "none": 0}
        for d, g in zip(r["dets"], gts):
            v = iou(d["boxes"], g) if d["boxes"] else np.zeros(0)
            hit = [(s, lab) for s, lab, x in zip(d["scores"], d["labels"], v) if x >= 0.5 and s >= best]
            key = "none" if not hit else GROUPS.get(max(hit)[1], "other")
            conf_tbl[key] += 1
        summary[name] = {
            "detector": r["detector"], "threads": r["threads"], "latency_ms": r["latency_ms"],
            "cpu_percent_of_pc": r["cpu_percent_of_pc"], "ram_peak_extra_mb": r["ram_peak_extra_mb"],
            "service_conf": best, "at_0.15": metrics(dog, gts, 0.15), "at_0.25": metrics(dog, gts, 0.25), "at_service_conf": metrics(dog, gts, best),
            "gt_matched_class_at_service_conf": conf_tbl,
            "subsets_at_service_conf": {k: {"n": int(m.sum()), **metrics([d for d, x in zip(dog, m) if x],
                                                                         [g for g, x in zip(gts, m) if x], best)}
                                        for k, m in subsets.items()},
        }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("cmd", choices=["run", "report"])
    a.add_argument("--det", choices=list(NAMES))
    a = a.parse_args()
    run_det(a.det) if a.cmd == "run" else report()
