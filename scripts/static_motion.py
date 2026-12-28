"""학습 분할 움직임 행동의 8장 창별 정지 점수 계산과, 임계값별 제외·잔존 창 수 집계.

정지 점수: 8장 창에서 이웃 프레임 사이 관절 15개와 박스 네 모서리의 이동 거리를 박스 대각선으로 나눈 값의
90백분위. 꼬리만 움직여도 평균에 묻히지 않도록 상위값을 쓴다. 창은 train_c와 같은 make_windows(stride 1).
학습 분할만 읽는다(조정 650 영상은 쓰지 않는다). 원본 zip은 읽기만 한다.

계산: python -m scripts.static_motion score "<원본 폴더>"   → outputs/static_filter/train_motion.csv
집계: python -m scripts.static_motion count 0.01 0.02 0.03  → 행동별 전체·제외·잔존 창 수, 창이 모두 빠지는 영상 수
"""
import json
import os
import sys
import zipfile

import numpy as np
import pandas as pd

from src.data.dataset import ROOT, make_windows

MOTION = ["BODYSHAKE", "TURN", "WALKRUN", "MOUNTING", "HEADING", "FEETUP", "FOOTUP", "TAILING"]
OUT = ROOT / "outputs" / "static_filter" / "train_motion.csv"


def points(a):
    """관절 15개 + 박스 네 모서리 (19, 2)와 박스 대각선. 없는 관절은 NaN."""
    kp = a.get("keypoints") or {}
    p = [(v["x"], v["y"]) if v else (np.nan, np.nan) for v in (kp.get(str(i)) for i in range(1, 16))]
    b = a["bounding_box"]
    x, y, w, h = b["x"], b["y"], b["width"], b["height"]
    return np.array(p + [(x, y), (x + w, y), (x, y + h), (x + w, y + h)], float), float(np.hypot(w, h))


def score(src):
    split = pd.read_csv(ROOT / "data" / "splits" / "train.csv")
    rows = []
    for cls in MOTION:
        vids = set(split.loc[split["cls"] == cls, "video"])
        idx = pd.read_csv(ROOT / "data" / "crops_unified" / f"train_{cls}.csv")
        idx = idx[idx["video"].isin(vids)].sort_values(["video", "frame"]).reset_index(drop=True)
        win = make_windows(idx, 1)
        lab = {}
        with zipfile.ZipFile(os.path.join(src, "Training", "DOG", f"[라벨]{cls}.zip")) as z:
            for n in z.namelist():
                v = os.path.basename(n)[:-5]
                if v in vids:
                    lab[v] = {a["frame_number"]: a for a in json.loads(z.read(n).decode("utf-8"))["annotations"]}
        first = win[:, 0]   # make_windows는 시작 위치 순서로 창을 낸다
        for v, g in idx.groupby("video", sort=False):
            fr = g["frame"].to_numpy()
            pts = [points(lab[v][n]) for n in fr]
            disp = np.array([np.linalg.norm(b[0] - a[0], axis=1) / ((a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:])])
            lo, hi = np.searchsorted(first, [g.index[0], g.index[-1] + 1])
            for r in win[lo:hi] - g.index[0]:
                rows.append((cls, v, int(fr[r[0]]), float(np.nanpercentile(disp[r[0]:r[-1]], 90))))
        print(cls, "창", hi if len(win) else 0, flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["cls", "video", "frame", "score"]).to_csv(OUT, index=False)
    print("저장", OUT, len(rows))


def count(thrs):
    df = pd.read_csv(OUT)
    for t in thrs:
        drop = df["score"] < t
        g = df.assign(drop=drop).groupby("cls")
        left = df[~drop].groupby("cls")["video"].nunique()
        tab = pd.DataFrame({"창": g.size(), "제외": g["drop"].sum(), "잔존": g.size() - g["drop"].sum(),
                            "영상": g["video"].nunique()})
        tab["창이 다 빠진 영상"] = tab["영상"] - left.reindex(tab.index).fillna(0).astype(int)
        tab["제외 비율"] = (tab["제외"] / tab["창"]).round(3)
        print(f"\n임계값 {t}\n{tab.to_string()}")


if __name__ == "__main__":
    if sys.argv[1] == "score":
        score(sys.argv[2])
    else:
        count([float(t) for t in sys.argv[2:]])
