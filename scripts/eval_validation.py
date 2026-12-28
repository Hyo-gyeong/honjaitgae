"""미사용 Validation 최종 평가(1회, 로컬 CPU). 설정은 평가 전에 고정했다.

- ⑤(발표 설정): YOLO11n dog만·0.10 → 5fps 연속 8장 창(4장 간격 + 구간 마지막 8장, 검출 4장 이상) →
  통합 크롭 R(2+1)D-18(models/c_unified/final.pt) → 창 확률 평균. 창이 없으면 판정 불가.
- 참고(이전 서비스 기본값): 같은 검출 박스로 a_reg 프레임 확률 평균. 검출이 한 장도 없으면 판정 불가.
- 보류 기준 0.4(채점 시 적용). 영상 단위 채점, 라벨은 zip 파일명.
서비스와 같은 함수(detector._yolo, inference.crop, pick_windows, unified_clip)를 쓴다.

점검(조정 영상, 650 평가와 같은 값이 나오는지): python scripts/eval_validation.py "<원본 폴더>" --check 3
본 평가:                                       python scripts/eval_validation.py "<원본 폴더>"
결과: outputs/validation_eval/<클래스>.pkl (클래스 단위로 저장, 중단되면 같은 명령으로 이어서)
"""
import argparse
import os
import pickle
import re
import sys
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import detector, inference  # noqa: E402
from src.data.clips import pick_windows  # noqa: E402
from src.data.dataset import CLASSES, unified_clip  # noqa: E402
from src.models.nets import ClipNet  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
OUT = ROOT / "outputs" / "validation_eval"
THREADS = 4


def video(z, names, areg, clip):
    """영상 하나: 프레임별 검출 박스와 a_reg 확률, ⑤ 창별 확률."""
    items, pa = [], []
    for n, (name, ts) in sorted(names.items()):
        bgr = cv2.imdecode(np.frombuffer(z.read(name), np.uint8), cv2.IMREAD_COLOR)
        box = detector._yolo(bgr)
        if box is not None and not (box[2] > 1 and box[3] > 1):
            box = None
        if box is not None:
            with torch.inference_mode():
                pa.append(areg(inference.crop(bgr, box)[None]).softmax(1)[0].numpy())
        items.append((n, ts, box, Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))))
    wins, pc = [], []
    for w in pick_windows(items):
        x = unified_clip([it[3] for it in w], [it[2] for it in w if it[2] is not None])
        with torch.inference_mode():
            pc.append(clip(x[None]).softmax(1)[0].numpy())
        wins.append([it[0] for it in w])
    return {"frames": [(n, ts, box) for n, ts, box, _ in items], "windows": wins,
            "areg": np.mean(pa, 0) if pa else None, "clip": np.mean(pc, 0) if pc else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--check", type=int, help="점검: 650 조정 영상 중 클래스당 이 수만, 결과는 저장하지 않고 기존 값과 비교")
    a = ap.parse_args()
    torch.set_num_threads(THREADS)
    assert detector.TARGET == ["dog"] and detector.SCORE == 0.10
    areg = inference.model()
    clip = ClipNet(len(CLASSES), pretrained=False)
    clip.load_state_dict(torch.load(ROOT / "models" / "c_unified" / "final.pt", map_location="cpu", weights_only=True))
    clip.eval()
    if a.check:
        old = pickle.loads((ROOT / "outputs" / "clip_eval" / "c_unified.pkl").read_bytes())["rows"]
        F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
        split, source = None, "Training"
    else:
        split, source = pd.read_csv(ROOT / "data" / "splits" / "test.csv"), "Validation"
        OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    for cls in CLASSES:
        path = OUT / f"{cls}.pkl"
        if not a.check and path.exists():
            continue   # 이미 끝난 클래스
        if a.check:
            vids = list(dict.fromkeys(k[1] for k in old if k[0] == cls))[:a.check]
        else:
            vids = list(split.loc[split["cls"] == cls, "video"])
        want, rows = set(vids), {}
        with zipfile.ZipFile(os.path.join(a.root, source, "DOG", f"[원천]{cls}.zip")) as z:
            names = {}
            for n in z.namelist():
                m = RE.search(n)
                if m and m[1] in want:
                    names.setdefault(m[1], {})[int(m[2])] = (n, int(m[3]))
            for v in vids:
                rows[v] = video(z, names.get(v, {}), areg, clip)
        if a.check:
            for v in vids:
                r, o = rows[v], old[(cls, v)]["yolo4_last"]
                pf = [f["p_yolo"] for f in F if f["cls"] == cls and f["video"] == v and f["p_yolo"] is not None]
                da = None if r["areg"] is None else float(np.abs(r["areg"] - np.mean(pf, 0)).max())
                dc = None if (r["clip"] is None) or (o is None) else float(np.abs(r["clip"] - o).max())
                print(cls, v, "a_reg 차이", da, "⑤ 차이", dc, "⑤ 판정 불가 일치", (r["clip"] is None) == (o is None))
        else:
            path.write_bytes(pickle.dumps(rows))
            print(cls, len(rows), f"{time.perf_counter() - t0:.0f}s", flush=True)
    print("끝", f"{time.perf_counter() - t0:.0f}s")


if __name__ == "__main__":
    main()
