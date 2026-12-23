"""반려견 영역을 잘라 224px 이미지로 저장한다 (원본 zip은 읽기만 한다).

입력: data/splits/*.csv, AI Hub [라벨]·[원천] zip
출력: data/crops/<Training|Validation>_<클래스>.zip  (<영상>/<프레임번호>.jpg)
      data/crops/<Training|Validation>_<클래스>.csv  (프레임 번호, 0~1로 정규화한 bbox)

클래스 단위로 완성본만 남기므로, 중단되면 같은 명령으로 이어서 실행한다.

사용: python src/data/preprocess.py "<원본 폴더>" [--limit 20] [--out data/crops]
"""
import argparse
import io
import json
import os
import re
import shutil
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SIZE = 224
MARGIN = 1.2          # bbox 긴 변에 곱하는 여유
MIN_FREE_GB = 8       # 디스크 여유가 이보다 작으면 중단
IMG_RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_\d+\.jpg$", re.I)

_zips = {}            # 작업 프로세스마다 zip을 한 번만 연다


def open_zip(path):
    if path not in _zips:
        _zips.clear()  # 지난 클래스의 zip 목록은 메모리에서 내린다
        _zips[path] = zipfile.ZipFile(path)
    return _zips[path]


def crop(raw, box):
    """bbox 중심의 정사각형을 잘라 JPEG로 만든다. 화면 밖은 검은색이 된다."""
    im = Image.open(io.BytesIO(raw))
    w, h = im.size
    side = max(box["width"], box["height"]) * MARGIN
    # 필요한 해상도까지만 디코딩해 속도를 높인다
    ratio = min(1.0, SIZE / side)
    im.draft("RGB", (int(w * ratio) + 1, int(h * ratio) + 1))
    im = im.convert("RGB")
    s = im.size[0] / w
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    area = [int(round(v * s)) for v in (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)]
    out = io.BytesIO()
    im.crop(area).resize((SIZE, SIZE), Image.BILINEAR).save(out, "JPEG", quality=90)
    norm = (box["x"] / w, box["y"] / h, box["width"] / w, box["height"] / h)
    return out.getvalue(), norm


def work(args):
    """영상 하나의 모든 프레임을 처리한다."""
    src, video, frames = args
    z = open_zip(src)
    result = []
    for n, name, box in frames:
        data, norm = crop(z.read(name), box)
        result.append((video, n, data, norm))
    return result


def build_jobs(label_zip, src_zip, videos):
    """영상별 (프레임 번호, 이미지 경로, bbox) 목록을 만든다."""
    names = {}
    with zipfile.ZipFile(src_zip) as z:
        for name in z.namelist():
            m = IMG_RE.search(name)
            if m and m[1] in videos:
                names.setdefault(m[1], []).append((int(m[2]), name))
    jobs = []
    with zipfile.ZipFile(label_zip) as z:
        for name in z.namelist():
            video = os.path.basename(name)[:-5]
            if video not in videos:
                continue
            boxes = {a["frame_number"]: a["bounding_box"]
                     for a in json.loads(z.read(name).decode("utf-8"))["annotations"]}
            jobs.append((src_zip, video, [(n, p, boxes[n]) for n, p in sorted(names[video])]))
    assert len(jobs) == len(videos), "라벨이나 이미지가 없는 영상이 있음"
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--limit", type=int, help="클래스당 영상 수 제한(점검용)")
    ap.add_argument("--out", default=str(ROOT / "data" / "crops"))
    ap.add_argument("--workers", type=int, default=max(1, os.cpu_count() - 1))
    ap.add_argument("--splits", nargs="+", default=["Training", "Validation"])
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    read = lambda n: pd.read_csv(ROOT / "data" / "splits" / f"{n}.csv")
    sets = {"Training": pd.concat([read("train"), read("tune")]), "Validation": read("test")}

    with ProcessPoolExecutor(a.workers) as pool:
        for split in a.splits:
            for cls, df in sets[split].groupby("cls"):
                index_path = out / f"{split}_{cls}.csv"
                if index_path.exists():
                    continue  # 이미 완성된 클래스
                free = shutil.disk_usage(out).free / 1e9
                if free < MIN_FREE_GB:
                    raise SystemExit(f"디스크 여유 {free:.1f}GB: 중단")
                t0 = time.time()
                base = os.path.join(a.root, split, "DOG")
                videos = set(df["video"].head(a.limit) if a.limit else df["video"])
                jobs = build_jobs(os.path.join(base, f"[라벨]{cls}.zip"),
                                  os.path.join(base, f"[원천]{cls}.zip"), videos)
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
