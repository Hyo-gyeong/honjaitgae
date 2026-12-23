"""라벨 점검용 표본: 학습 세트에서 행동별 20건을 무작위로 뽑아 이미지를 한 장에 모은다.

사용: python -X utf8 scripts/sample_labels.py
"""
import io
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data.dataset import ROOT, load_frames

PER_CLASS, ROWS, COLS, SIZE = 20, 10, 10, 120
out = ROOT / "outputs" / "label_check"
out.mkdir(parents=True, exist_ok=True)

frames = load_frames("train").sort_values(["cls", "video", "frame"])
videos = frames.drop_duplicates("video").groupby("cls").sample(PER_CLASS, random_state=42)
videos["no"] = videos.groupby("cls").cumcount() + 1
videos[["cls", "no", "video"]].to_csv(out / "sample.csv", index=False)

for cls, picked in videos.groupby("cls"):
    with zipfile.ZipFile(picked["zip"].iloc[0]) as z:
        for page in range(0, PER_CLASS, ROWS):
            sheet = Image.new("RGB", (COLS * SIZE, ROWS * SIZE))
            draw = ImageDraw.Draw(sheet)
            for r, row in enumerate(picked.iloc[page:page + ROWS].itertuples()):
                f = frames.loc[frames["video"] == row.video, "frame"].to_numpy()
                # 영상 전체에서 고르게 최대 COLS장
                for c, n in enumerate(f[np.unique(np.linspace(0, len(f) - 1, COLS).round().astype(int))]):
                    im = Image.open(io.BytesIO(z.read(f"{row.video}/{n}.jpg"))).resize((SIZE, SIZE))
                    sheet.paste(im, (c * SIZE, r * SIZE))
                draw.rectangle((0, r * SIZE, 24, r * SIZE + 14), fill="black")
                draw.text((4, r * SIZE + 1), str(row.no), fill="yellow")
            sheet.save(out / f"{cls}_{page // ROWS + 1}.jpg", quality=88)
print(len(videos), "건")
