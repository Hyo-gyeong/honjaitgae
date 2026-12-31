"""미사용 Validation 최종 평가를 GPU 서버에서 나눠 돌린다. 설정과 판정 방식은 eval_validation.py와 같다.

- 입력: 원천 zip 대신 서버에 풀어 둔 이미지 폴더(<data>/<클래스>/<zip 안 경로>)를 읽는다.
- 모델(a_reg, 통합 크롭 R(2+1)D-18)은 GPU, 개 검출(YOLO11n ONNX)은 CPU에서 돈다.
- 한 작업은 한 클래스의 영상 일부(--shard i --shards n)만 맡는다. 여러 작업을 동시에 띄운다.

점검(조정 영상, 650 평가와 같은 값이 나오는지): python scripts/eval_validation_gpu.py --data data/val_eval_check --check
본 평가 한 조각:                                  python scripts/eval_validation_gpu.py --data data/val_eval --cls SIT --shard 0 --shards 3
합치기(모든 조각이 끝난 뒤):                      python scripts/eval_validation_gpu.py --merge
결과: outputs/validation_eval_gpu/<클래스>_<i>.pkl → 합치면 outputs/validation_eval/<클래스>.pkl (score_validation.py 입력)
"""
import argparse
import os
import pickle
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import config, detector, inference  # noqa: E402
from src.data.clips import pick_windows  # noqa: E402
from src.data.dataset import CLASSES, unified_clip  # noqa: E402
from src.models.nets import ClipNet  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
PART = ROOT / "outputs" / "validation_eval_gpu"
OUT = ROOT / "outputs" / "validation_eval"
DEV = torch.device("cuda")


def load_detector(threads):
    """검출 세션을 스레드 수를 정해 미리 만든다(여러 작업이 동시에 돌 때 CPU를 나눠 쓰도록)."""
    import ast
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    o.inter_op_num_threads = 1
    s = ort.InferenceSession(str(config.DETECTOR_WEIGHTS), o, providers=["CPUExecutionProvider"])
    names = ast.literal_eval(s.get_modelmeta().custom_metadata_map["names"])
    detector._ids = np.array([k for k, v in names.items() if v in detector.TARGET])
    detector._sess = s


def index(folder, want):
    """폴더 안 이미지를 영상별 {프레임 번호: (경로, 타임스탬프)}로 모은다."""
    names = {}
    for dirpath, _, files in os.walk(folder):
        for f in files:
            p = os.path.join(dirpath, f)
            m = RE.search(p.replace(os.sep, "/"))
            if m and m[1] in want:
                names.setdefault(m[1], {})[int(m[2])] = (p, int(m[3]))
    return names


def video(frames, areg, clip):
    """영상 하나: 프레임별 검출 박스와 a_reg 확률, ⑤ 창별 확률(eval_validation.video와 같은 순서)."""
    items, pa = [], []
    for n, (path, ts) in sorted(frames.items()):
        bgr = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        box = detector._yolo(bgr)
        if box is not None and not (box[2] > 1 and box[3] > 1):
            box = None
        if box is not None:
            with torch.inference_mode():
                pa.append(areg(inference.crop(bgr, box)[None].to(DEV)).softmax(1)[0].cpu().numpy())
        items.append((n, ts, box, Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))))
    wins, pc = [], []
    for w in pick_windows(items):
        x = unified_clip([it[3] for it in w], [it[2] for it in w if it[2] is not None])
        with torch.inference_mode():
            pc.append(clip(x[None].to(DEV)).softmax(1)[0].cpu().numpy())
        wins.append([it[0] for it in w])
    return {"frames": [(n, ts, box) for n, ts, box, _ in items], "windows": wins,
            "areg": np.mean(pa, 0) if pa else None, "clip": np.mean(pc, 0) if pc else None}


def models():
    assert detector.TARGET == ["dog"] and detector.SCORE == 0.10
    areg = inference.model().to(DEV)
    clip = ClipNet(len(CLASSES), pretrained=False)
    clip.load_state_dict(torch.load(ROOT / "models" / "c_unified" / "final.pt", map_location="cpu", weights_only=True))
    return areg, clip.to(DEV).eval()


def check(data):
    """조정 영상 클래스당 1개: 로컬 CPU 650 평가 값과 비교한다."""
    old = pickle.loads((ROOT / "outputs" / "clip_eval" / "c_unified.pkl").read_bytes())["rows"]
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    areg, clip = models()
    t0 = time.perf_counter()
    nimg = 0
    for cls in CLASSES:
        v = list(dict.fromkeys(k[1] for k in old if k[0] == cls))[0]
        frames = index(os.path.join(data, cls), {v}).get(v, {})
        nimg += len(frames)
        r, o = video(frames, areg, clip), old[(cls, v)]["yolo4_last"]
        pf = [f["p_yolo"] for f in F if f["cls"] == cls and f["video"] == v and f["p_yolo"] is not None]
        da = None if r["areg"] is None else float(np.abs(r["areg"] - np.mean(pf, 0)).max())
        dc = None if (r["clip"] is None) or (o is None) else float(np.abs(r["clip"] - o).max())
        print(cls, v, "a_reg 차이", da, "⑤ 차이", dc, "⑤ 판정 불가 일치", (r["clip"] is None) == (o is None), flush=True)
    dt = time.perf_counter() - t0
    print(f"이미지 {nimg}장 {dt:.1f}s, 장당 {dt / max(nimg, 1):.3f}s")


def run(data, cls, shard, shards):
    path = PART / f"{cls}_{shard}.pkl"
    if path.exists():
        return  # 이미 끝난 조각
    split = pd.read_csv(ROOT / "data" / "splits" / "test.csv")
    vids = sorted(split.loc[split["cls"] == cls, "video"])[shard::shards]
    areg, clip = models()
    names = index(os.path.join(data, cls), set(vids))
    t0, rows = time.perf_counter(), {}
    for i, v in enumerate(vids):
        rows[v] = video(names.get(v, {}), areg, clip)
        if i % 20 == 0:
            print(cls, shard, f"{i}/{len(vids)}", f"{time.perf_counter() - t0:.0f}s", flush=True)
    PART.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(pickle.dumps(rows))
    tmp.replace(path)
    print(cls, shard, "끝", len(rows), f"{time.perf_counter() - t0:.0f}s", flush=True)


def merge():
    """조각을 클래스별로 합쳐 score_validation.py가 읽는 형식으로 저장한다. 빠진 영상이 있으면 멈춘다."""
    split = pd.read_csv(ROOT / "data" / "splits" / "test.csv")
    OUT.mkdir(parents=True, exist_ok=True)
    for cls in CLASSES:
        rows = {}
        for p in sorted(PART.glob(f"{cls}_*.pkl")):
            rows.update(pickle.loads(p.read_bytes()))
        want = set(split.loc[split["cls"] == cls, "video"])
        assert set(rows) == want, f"{cls}: {len(want - set(rows))}개 영상 없음"
        (OUT / f"{cls}.pkl").write_bytes(pickle.dumps(rows))
        print(cls, len(rows))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--cls")
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    if a.merge:
        return merge()
    torch.set_num_threads(2)
    load_detector(a.threads)
    if a.check:
        check(a.data)
    else:
        run(a.data, a.cls, a.shard, a.shards)


if __name__ == "__main__":
    main()
