"""시연용 MP4 만들기(로컬 전용, 저장소에 올리지 않는 outputs/demo_videos/에 저장).

조정 세트(650 영상)에서 ⑤가 확신 있게 맞히고 행동이 사진에 분명히 보이는 영상을 골랐다.
영상마다 5fps로 이어지는 가장 긴 구간(150~260ms 간격)의 원천 JPEG만 이어 5fps MP4로 만든다. 서로 떨어진 구간은 붙이지 않는다.
사용(저장소 루트, .venv): python scripts/make_demo_mp4.py "<원본 폴더>"
"""
import os
import re
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
PICK = [("TURN", "dog-turn-079751"), ("SIT", "dog-sit-098058"), ("FEETUP", "dog-feetup-065964"),
        ("WALKRUN", "dog-walkrun-034822")]


def main(src):
    out = ROOT / "outputs" / "demo_videos"
    out.mkdir(parents=True, exist_ok=True)
    for cls, vid in PICK:
        with zipfile.ZipFile(os.path.join(src, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            fr = sorted((int(m[3]), n) for n in z.namelist() if (m := RE.search(n)) and m[1] == vid)
            runs, cur = [], fr[:1]
            for a, b in zip(fr, fr[1:]):
                if 150 <= b[0] - a[0] <= 260:
                    cur.append(b)
                else:
                    runs.append(cur)
                    cur = [b]
            runs.append(cur)
            run = max(runs, key=len)
            imgs = [cv2.imdecode(np.frombuffer(z.read(n), np.uint8), cv2.IMREAD_COLOR) for _, n in run]
        h, w = imgs[0].shape[:2]
        path = out / f"{cls}_{vid}.mp4"
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 5, (w, h))
        for im in imgs:
            vw.write(im)
        vw.release()
        print(path.name, f"{len(run)}장 {run[0][0]}~{run[-1][0]}ms {w}x{h}")


if __name__ == "__main__":
    main(sys.argv[1])
