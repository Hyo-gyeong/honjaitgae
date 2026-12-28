"""dog만 인정한 검출 모델 비교: YOLO11n ONNX 320 vs YOLOX-Nano ONNX 416 (CPU).

조건
- 두 모델 모두 출력의 dog 클래스 점수만 읽는다. 다른 클래스는 보지 않는다.
  YOLO11n: 앵커별 dog 점수(COCO 16번). YOLOX: obj × cls_dog. 전체 클래스 argmax를 먼저 하지 않는다.
- dog 후보(점수 ≥ 0.001)에 NMS(IoU 0.5), 최대 100개. CPU 4스레드.
- 전처리·출력 해석은 모델별 공식 방식. 입력 크기는 ONNX 고정값(320, 416)이라 다르다.
- 비교용으로 현재 서비스 설정(YOLO11n, 동물 7종, 0.25, 박스 1개)도 같은 이미지로 돌린다.

이미지
- aihub: 조정 세트 1,300장(data/detector_bench/sample.pkl, 정답 박스 있음)
- negatives: 점검 통과한 개 없는 이미지(eval_negatives.py v2 목록과 같음)
- petcam: data/petcam_dog/ (정답 박스 없음, 최고 점수 박스를 사람이 보고 판정)

시간: 전처리부터 NMS까지(이미지 디코딩 제외), 준비 실행 10장 제외.

사용(저장소 루트, .venv):
  python scripts/bench_dog_only.py run            # 검출 결과 저장
  python scripts/bench_dog_only.py sheets <폴더>  # 펫캠 판정용 모음 이미지
  python scripts/bench_dog_only.py report         # 표 계산(펫캠은 judge.json 필요)
결과: outputs/detectors/dog_only/
"""
import argparse
import ast
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch
import torchvision
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from backend.app import detector  # noqa: E402
from bench_detectors import ap, iou, load_images, match  # noqa: E402
from eval_negatives import EXCLUDE, EXCLUDE_V2, OLD_ANIMALS, OLD_SCORE, TYPES  # noqa: E402

OUT = ROOT / "outputs" / "detectors" / "dog_only"
W = ROOT / "models" / "detectors"
THREADS, NMS_IOU, MAX_DET, PRE = 4, 0.5, 100, 0.001
DOG = 16
MODELS = {"yolo11n": "YOLO11n ONNX 320 (dog)", "yolox": "YOLOX-Nano ONNX 416 (dog)", "service": "서비스 설정 (YOLO11n, 동물 7종, 0.25)"}
DUPLICATES = {"imgi_603", "imgi_552", "imgi_62"}  # 펫캠 내부 중복(136=603, 36=552, 566=62) 중 뒤쪽
UNCLEAR = {"imgi_114", "imgi_584"}  # 개인지 불분명
GRID = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50]


def session(path):
    so = ort.SessionOptions()
    so.intra_op_num_threads, so.inter_op_num_threads = THREADS, 1
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


def nms(b, s):
    if len(s) == 0:
        return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
    k = torchvision.ops.nms(torch.as_tensor(b, dtype=torch.float32), torch.as_tensor(s, dtype=torch.float32), NMS_IOU)[:MAX_DET].numpy()
    return b[k], s[k]


def clip(b, w, h):
    b[:, [0, 2]] = b[:, [0, 2]].clip(0, w)
    b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
    return b


def build(name):
    """BGR 이미지 → (boxes xyxy, scores) 점수 내림차순"""
    torch.set_num_threads(THREADS)
    if name == "yolox":
        sess, S = session(W / "yolox_nano.onnx"), 416
        g, st = [], []
        for s in (8, 16, 32):
            xv, yv = np.meshgrid(np.arange(S // s), np.arange(S // s))
            g.append(np.stack((xv, yv), 2).reshape(-1, 2))
            st.append(np.full((g[-1].shape[0], 1), s))
        g, st = np.concatenate(g), np.concatenate(st)

        def run(img):
            h, w = img.shape[:2]
            r = min(S / h, S / w)
            pad = np.full((S, S, 3), 114, np.uint8)  # 공식 방식: BGR, 왼쪽 위 배치, 114 채움, 정규화 없음
            pad[:int(h * r), :int(w * r)] = cv2.resize(img, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
            o = sess.run(None, {"images": np.ascontiguousarray(pad.transpose(2, 0, 1)[None], dtype=np.float32)})[0][0]
            s = o[:, 4] * o[:, 5 + DOG]
            k = s >= PRE
            xy, wh = (o[k, :2] + g[k]) * st[k], np.exp(o[k, 2:4]) * st[k]
            b = clip(np.concatenate([xy - wh / 2, xy + wh / 2], 1) / r, w, h).astype(np.float32)
            return nms(b, s[k].astype(np.float32))
        return run

    sess = session(W / "yolo11n.onnx")
    names = ast.literal_eval(sess.get_modelmeta().custom_metadata_map["names"])
    assert names[DOG] == "dog"
    ids = np.array([k for k, v in names.items() if v in OLD_ANIMALS])

    def decode(out, i, img, r, left, top):
        cx, cy, bw, bh = out[:4, i]
        b = np.stack([(cx - bw / 2 - left) / r, (cy - bh / 2 - top) / r, (cx + bw / 2 - left) / r, (cy + bh / 2 - top) / r], -1)
        return clip(b.reshape(-1, 4), img.shape[1], img.shape[0]).astype(np.float32)

    if name == "yolo11n":
        def run(img):
            x, r, left, top = detector._letterbox(img)
            out = sess.run(None, {"images": x})[0][0]  # (84, N)
            s = out[4 + DOG]
            k = np.flatnonzero(s >= PRE)
            return nms(decode(out, k, img, r, left, top), s[k].astype(np.float32))
        return run

    def run(img):  # 서비스: 7종 중 최고 점수 앵커 1개, 0.25 이상
        x, r, left, top = detector._letterbox(img)
        out = sess.run(None, {"images": x})[0][0]
        s = out[4:][ids].max(0)
        i = int(s.argmax())
        if s[i] < OLD_SCORE:
            return np.zeros((0, 4), np.float32), np.zeros(0, np.float32)
        return decode(out, np.array([i]), img, r, left, top), np.array([s[i]], np.float32)
    return run


def file_sets():
    old, new = ROOT / "data" / "negatives", ROOT / "data" / "negatives_v2"
    neg = []
    for t in TYPES:
        base = old if t == "person" else new
        neg += [p for p in sorted((base / t).iterdir()) if f"{t}/{p.name}" not in EXCLUDE | EXCLUDE_V2
                and not (t == "empty_room" and p.name.startswith("imgi_388_"))]
    return neg, sorted((ROOT / "data" / "petcam_dog").iterdir())


def bgr(p):
    return np.asarray(Image.open(p).convert("RGB"))[:, :, ::-1].copy()


def run_all():
    items, ai = load_images()
    neg, pet = file_sets()
    sets = {"aihub": (list(range(len(ai))), ai), "negatives": ([p.relative_to(p.parents[1]).as_posix() for p in neg], [bgr(p) for p in neg]),
            "petcam": ([p.name for p in pet], [bgr(p) for p in pet])}
    OUT.mkdir(parents=True, exist_ok=True)
    for m in MODELS:
        run = build(m)
        for img in ai[:10]:
            run(img)
        res = {"model": MODELS[m], "threads": THREADS}
        for k, (ids, imgs) in sets.items():
            rows, lat = [], []
            for i, img in zip(ids, imgs):
                t = time.perf_counter()
                b, s = run(img)
                lat.append((time.perf_counter() - t) * 1000)
                rows.append({"id": i, "boxes": np.round(b, 1).tolist(), "scores": np.round(s, 4).tolist()})
            res[k] = {"rows": rows, "latency_ms": lat}
        lat = np.array(res["aihub"]["latency_ms"])
        print(m, f"aihub {lat.mean():.1f}ms p95 {np.percentile(lat, 95):.1f}")
        (OUT / f"dets_{m}.json").write_text(json.dumps(res), encoding="utf-8")


def sheets(folder):
    """펫캠: 왼쪽 YOLO11n(하늘색), 오른쪽 YOLOX(빨간색)의 최고 점수 dog 박스와 점수."""
    d = {m: {r["id"]: r for r in json.loads((OUT / f"dets_{m}.json").read_text(encoding="utf-8"))["petcam"]["rows"]} for m in ("yolo11n", "yolox")}
    files = list(d["yolo11n"])
    for st in range(0, len(files), 8):
        part = files[st:st + 8]
        sh = Image.new("RGB", (1480, len(part) * 380), "white")
        dr = ImageDraw.Draw(sh)
        for i, f in enumerate(part):
            for j, (m, c) in enumerate((("yolo11n", "cyan"), ("yolox", "red"))):
                im = Image.open(ROOT / "data" / "petcam_dog" / f).convert("RGB")
                r = d[m][f]
                if r["scores"]:
                    ImageDraw.Draw(im).rectangle(r["boxes"][0], outline=c, width=max(3, im.width // 120))
                im.thumbnail((730, 350))
                sh.paste(im, (j * 740 + 5, i * 380 + 2))
                lab = f"{st + i + 1}. {f[:38]}  {m}: " + (f"{r['scores'][0]:.3f}" if r["scores"] else "none")
                dr.rectangle((j * 740, i * 380 + 355, j * 740 + 740, i * 380 + 378), fill="black")
                dr.text((j * 740 + 5, i * 380 + 360), lab, fill="yellow")
        sh.save(Path(folder) / f"dogonly_{st // 8}.jpg", quality=85)


def top(r):
    return r["scores"][0] if r["scores"] else 0.0


def report():
    items, _ = load_images()
    gts = [it["gt"] for it in items]
    D = {m: json.loads((OUT / f"dets_{m}.json").read_text(encoding="utf-8")) for m in MODELS}
    judge = json.loads((OUT / "judge.json").read_text(encoding="utf-8"))  # {모델: {파일: 박스가 실제 개인가}}
    old = json.loads((ROOT / "outputs/detectors/petcam/judge.json").read_text(encoding="utf-8"))["rows"]
    judge["service"] = {j["file"]: j["service_ok"] for j in old}  # 서비스 박스는 이전 점검과 같은 박스(아래에서 좌표로 확인)
    stem = lambda f: f.split("_")[0] + "_" + f.split("_")[1]  # noqa: E731
    pet_unique = [f for f in judge["yolo11n"] if stem(f) not in DUPLICATES]
    pet_clear = [f for f in pet_unique if stem(f) not in UNCLEAR]
    old_boxes = {r["file"]: r["service"] for r in json.loads((ROOT / "outputs/detectors/petcam/boxes.json").read_text(encoding="utf-8"))}
    for r in D["service"]["petcam"]["rows"]:
        o = old_boxes[r["id"]]
        assert bool(r["scores"]) == bool(o), r["id"]
        if o:  # 이전 박스(xywh, 자르기 전)와 IoU 0.99 이상이면 같은 박스
            x, y, w, h = o["box"]
            im = Image.open(ROOT / "data" / "petcam_dog" / r["id"])
            ob = clip(np.array([[x, y, x + w, y + h]]), im.width, im.height)[0]
            assert iou(r["boxes"][0], ob)[0] >= 0.99, r["id"]

    def at(m, c):
        a = D[m]["aihub"]["rows"]
        hit = [bool(r["scores"]) and r["scores"][0] >= c and iou(r["boxes"][0], g)[0] >= 0.5 for r, g in zip(a, gts)]
        s, tp = match(a, gts, 0.5)
        k = s >= c
        n, t = int(k.sum()), int(tp[k].sum())
        p, rc = (t / n if n else 0.0), t / len(gts)
        neg = D[m]["negatives"]["rows"]
        fp = {t_: sum(top(r) >= c for r in neg if r["id"].startswith(t_ + "/")) for t_ in TYPES}
        pet = {r["id"]: top(r) >= c and judge[m][r["id"]] for r in D[m]["petcam"]["rows"]}
        return {"thr": c, "top1_hit": round(float(np.mean(hit)), 3), "P": round(p, 3), "R": round(rc, 3),
                "F1": round(2 * p * rc / (p + rc), 3) if p + rc else 0.0,
                "neg_fp": fp, "neg_fp_total": sum(fp.values()),
                "petcam_unique": sum(pet[f] for f in pet_unique), "petcam_clear": sum(pet[f] for f in pet_clear)}

    neg_n = {t_: sum(r["id"].startswith(t_ + "/") for r in D["yolo11n"]["negatives"]["rows"]) for t_ in TYPES}
    out = {"n": {"aihub": len(gts), "negatives": neg_n, "petcam_unique": len(pet_unique), "petcam_clear": len(pet_clear)}}
    for m in ("yolo11n", "yolox"):
        a = D[m]["aihub"]["rows"]
        lat = np.array(sum((D[m][k]["latency_ms"] for k in ("aihub", "negatives", "petcam")), []))
        out[m] = {"mAP50": round(ap(a, gts, 0.5), 3), "mAP50_95": round(float(np.mean([ap(a, gts, t) for t in np.arange(0.5, 0.96, 0.05)])), 3),
                  "latency_aihub": {"mean": round(float(np.mean(D[m]["aihub"]["latency_ms"])), 1), "p95": round(float(np.percentile(D[m]["aihub"]["latency_ms"], 95)), 1)},
                  "latency_all": {"mean": round(float(lat.mean()), 1), "p95": round(float(np.percentile(lat, 95)), 1)},
                  "grid": [at(m, c) for c in GRID]}
        # 오검출 수준 맞추기: 0.01 간격으로 (오검출 총수, top-1 검출률, 펫캠) 곡선
        out[m]["curve"] = [{k: v for k, v in at(m, c).items() if k in ("thr", "top1_hit", "R", "neg_fp_total", "neg_fp", "petcam_unique")}
                           for c in np.round(np.arange(0.02, 0.91, 0.01), 2)]
    # 오검출 수준 맞춤 규칙: 오검출 총수 ≤ k를 지키는 점수 기준 중 top-1 검출률이 가장 높은 지점(같으면 낮은 기준). 없으면 None
    out["matched"] = []
    for k in (0, 1, 2, 3, 5, 10, 15, 20, 30):
        row = {"max_fp": k}
        for m in ("yolo11n", "yolox"):
            ok = [c for c in out[m]["curve"] if c["neg_fp_total"] <= k]
            row[m] = max(ok, key=lambda c: (c["top1_hit"], -c["thr"])) if ok else None
        out["matched"].append(row)
    lat = D["service"]["aihub"]["latency_ms"]
    out["service"] = {**at("service", 0.25), "latency_aihub": {"mean": round(float(np.mean(lat)), 1), "p95": round(float(np.percentile(lat, 95)), 1)}}
    (OUT / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=lambda o: o.item()), encoding="utf-8")
    print("saved", OUT / "summary.json")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("cmd", choices=["run", "sheets", "report"])
    a.add_argument("folder", nargs="?")
    a = a.parse_args()
    {"run": run_all, "sheets": lambda: sheets(a.folder), "report": report}[a.cmd]()
