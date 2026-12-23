"""실내 영상을 학습·조정·평가로 나눈다 (라벨 zip을 읽기 전용으로 사용).

- 학습/조정: Training 실내 영상을 (견종, 성별, 나이, 중성화) 조합 단위로 80/20 분할
- 평가: Validation 실내 영상 전체

같은 조합의 영상이 학습과 조정에 나뉘어 들어가지 않게 해 개체 누출 위험을 줄인다.

사용: python scripts/make_split.py "<Training/DOG와 Validation/DOG가 있는 폴더>"
"""
import json
import os
import sys
import zipfile
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

OUT = Path(__file__).resolve().parents[1] / "data" / "splits"
SEED = 42


def read_indoor(base):
    """라벨 zip에서 실내 영상의 클래스, 영상 이름, 그룹 키를 모은다."""
    rows = []
    for fn in sorted(f for f in os.listdir(base) if f.startswith("[라벨]")):
        with zipfile.ZipFile(os.path.join(base, fn)) as z:
            for info in z.infolist():
                if not info.filename.lower().endswith(".json"):
                    continue
                m = json.loads(z.read(info).decode("utf-8"))["metadata"]
                if m["location"] != "실내":
                    continue
                a = m["animal"]
                rows.append({
                    "cls": fn[4:-4],  # 라벨은 한글 문자열이 아니라 zip 파일명(클래스 코드)
                    "video": os.path.basename(info.filename)[:-5],
                    "group": "|".join(str(a.get(k)) for k in ("breed", "gender", "age", "neuter")),
                })
    return pd.DataFrame(rows)


def main(root):
    trainval = read_indoor(os.path.join(root, "Training", "DOG"))
    test = read_indoor(os.path.join(root, "Validation", "DOG"))

    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    tr, tu = next(folds.split(trainval, trainval["cls"], trainval["group"]))
    train, tune = trainval.iloc[tr], trainval.iloc[tu]

    assert not set(train["group"]) & set(tune["group"]), "학습·조정에 같은 그룹이 있음"
    for name, df in (("train", train), ("tune", tune), ("test", test)):
        assert not df.duplicated(["cls", "video"]).any(), f"{name}에 중복 영상이 있음"

    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in (("train", train), ("tune", tune), ("test", test)):
        df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8")

    table = pd.DataFrame({n: d["cls"].value_counts() for n, d in
                          (("train", train), ("tune", tune), ("test", test))}).fillna(0).astype(int)
    table["tune%"] = (table["tune"] / (table["train"] + table["tune"]) * 100).round(1)
    print(table.to_string())
    print("합계:", len(train), len(tune), len(test), "| Training 실내:", len(trainval))
    print("그룹 수:", train["group"].nunique(), tune["group"].nunique(), test["group"].nunique())

    # 평가 해석용: 평가 영상 중 학습에 같은 조합이 있는 비율, 같은 영상 이름이 있는지
    print(f"평가 영상 중 학습과 조합이 겹치는 비율: {test['group'].isin(train['group']).mean():.1%}")
    print("Training과 이름이 같은 평가 영상:", test["video"].isin(trainval["video"]).sum())
    print("여러 클래스에 나타나는 영상 이름:",
          (trainval.groupby("video")["cls"].nunique() > 1).sum())


if __name__ == "__main__":
    main(sys.argv[1])
