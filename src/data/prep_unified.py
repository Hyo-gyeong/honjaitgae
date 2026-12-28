"""통합 크롭(8장 공통 영역) 학습용 전처리. 원본 zip은 읽기만 한다.

8장 창마다 박스 합집합의 긴 변 1.2배 정사각형(창 정사각형)을 쓴다. 창은 학습 중에 무작위로 고르므로,
5fps 연속 구간마다 그 구간의 모든 창 정사각형을 덮는 정사각형 하나로 프레임을 잘라 224px로 저장한다.
학습 때 ClipDataset(unified=True)이 저장 이미지 안에서 창 정사각형을 다시 자른다.
8장이 안 되는 구간의 프레임은 창을 만들 수 없으므로 저장하지 않는다.

출력: data/crops_unified/<train|tune>_<클래스>.zip (<영상>/<프레임번호>.jpg, 224px, JPEG 품질 90)
      data/crops_unified/<train|tune>_<클래스>.csv (video, frame, 저장 이미지 기준 0~1 정답 박스 x, y, w, h)
클래스 단위로 완성본만 남기므로, 중단되면 같은 명령으로 이어서 실행한다.

사용(저장소 루트, .venv): python -m src.data.prep_unified "<원본 폴더>" [--limit 2] [--splits train tune]
"""
import argparse
import io
import os
import shutil
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from src.data.dataset import SEQ_LEN, STEPS, unified_square
from src.data.preprocess import build_jobs, open_zip

ROOT = Path(__file__).resolve().parents[2]
SIZE = 224
MIN_FREE_GB = 1.5   # 디스크 여유가 이보다 작으면 중단


def runs(nums):
    """프레임 번호가 5fps 간격(STEPS)으로 이어지는 구간 중 8장 이상인 것."""
    out, cur = [], nums[:1]
    for a, b in zip(nums, nums[1:]):
        if b - a in STEPS:
            cur.append(b)
        else:
            out.append(cur)
            cur = [b]
    out.append(cur)
    return [r for r in out if len(r) >= SEQ_LEN]


def cover(boxes):
    """구간의 모든 8장 창 정사각형을 덮는 정사각형 (x1, y1, 한 변)."""
    sq = np.array([unified_square(boxes[s:s + SEQ_LEN]) for s in range(len(boxes) - SEQ_LEN + 1)])
    x1, y1 = sq[:, 0].min(), sq[:, 1].min()
    x2, y2 = (sq[:, 0] + sq[:, 2]).max(), (sq[:, 1] + sq[:, 2]).max()
    side = max(x2 - x1, y2 - y1)
    return (x1 + x2) / 2 - side / 2, (y1 + y2) / 2 - side / 2, side


def work(args):
    """영상 하나: 구간마다 덮는 정사각형으로 자른 224px JPEG와 정규화 박스."""
    src, video, frames = args
    z = open_zip(src)
    by_num = {n: (p, b) for n, p, b in frames}
    result = []
    for run in runs(sorted(by_num)):
        boxes = [(b["x"], b["y"], b["width"], b["height"]) for b in (by_num[n][1] for n in run)]
        x1, y1, side = cover(boxes)
        area = [int(round(v)) for v in (x1, y1, x1 + side, y1 + side)]
        for n, (x, y, w, h) in zip(run, boxes):
            im = Image.open(io.BytesIO(z.read(by_num[n][0]))).convert("RGB")
            out = io.BytesIO()
            im.crop(area).resize((SIZE, SIZE), Image.BILINEAR).save(out, "JPEG", quality=90)
            s = area[2] - area[0]
            result.append((video, n, out.getvalue(), ((x - area[0]) / s, (y - area[1]) / s, w / s, h / s)))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--limit", type=int, help="클래스당 영상 수 제한(점검용)")
    ap.add_argument("--out", default=str(ROOT / "data" / "crops_unified"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--splits", nargs="+", default=["train", "tune"])
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = os.path.join(a.root, "Training", "DOG")
    with ProcessPoolExecutor(a.workers) as pool:
        for split in a.splits:
            for cls, df in pd.read_csv(ROOT / "data" / "splits" / f"{split}.csv").groupby("cls"):
                index_path = out / f"{split}_{cls}.csv"
                if index_path.exists():
                    continue  # 이미 완성된 클래스
                free = shutil.disk_usage(out).free / 1e9
                if free < MIN_FREE_GB:
                    raise SystemExit(f"디스크 여유 {free:.1f}GB: 중단")
                t0 = time.time()
                videos = set(df["video"].head(a.limit) if a.limit else df["video"])
                jobs = build_jobs(os.path.join(base, f"[라벨]{cls}.zip"), os.path.join(base, f"[원천]{cls}.zip"), videos)
                rows = []
                tmp = out / f"{split}_{cls}.zip.tmp"
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
                    for frames in pool.map(work, jobs, chunksize=4):
                        for video, n, data, norm in frames:
                            z.writestr(f"{video}/{n}.jpg", data)
                            rows.append((video, n, *(round(v, 5) for v in norm)))
                tmp.replace(out / f"{split}_{cls}.zip")
                pd.DataFrame(rows, columns=["video", "frame", "x", "y", "w", "h"]).to_csv(index_path, index=False)
                mb = (out / f"{split}_{cls}.zip").stat().st_size / 1e6
                print(f"{split} {cls}: 영상 {len(jobs)}, 이미지 {len(rows)}, {mb:.0f}MB, {time.time() - t0:.0f}초",
                      flush=True)


if __name__ == "__main__":
    main()
