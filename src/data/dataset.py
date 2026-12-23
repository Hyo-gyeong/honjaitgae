"""크롭 zip과 분할 CSV를 읽는 Dataset."""
import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch.utils.data import Dataset
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parents[2]
CLASSES = ["BODYLOWER", "BODYSCRATCH", "BODYSHAKE", "FEETUP", "FOOTUP", "HEADING", "LYING",
           "MOUNTING", "SIT", "TAILING", "TAILLOW", "TURN", "WALKRUN"]
STEPS = (5, 6)  # 5fps(200ms)로 추출한 프레임 번호 간격. 25fps 원본은 5, 30fps 원본은 6
SEQ_LEN = 8   # 모델 B 입력 길이 (약 1.6초)

NORM = T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])  # ImageNet 기준
TRAIN_TF = T.Compose([
    T.RandomResizedCrop(224, scale=(0.7, 1.0), ratio=(0.9, 1.1)),
    T.RandomHorizontalFlip(),
    T.ColorJitter(0.3, 0.3, 0.2),
    T.ToTensor(), NORM,
])
# 과적합을 줄이기 위한 강한 증강: 더 넓은 크롭, 밝기·대비, 흐림, 가림
STRONG_TF = T.Compose([
    T.RandomResizedCrop(224, scale=(0.5, 1.0), ratio=(0.8, 1.25)),
    T.RandomHorizontalFlip(),
    T.ColorJitter(0.4, 0.4, 0.3, 0.03),
    T.RandomApply([T.GaussianBlur(5, (0.1, 2.0))], p=0.3),
    T.RandomGrayscale(0.05),
    T.ToTensor(), NORM,
    T.RandomErasing(p=0.25, scale=(0.02, 0.15)),
])
EVAL_TF = T.Compose([T.ToTensor(), NORM])


def load_frames(split, data=ROOT / "data", limit=None):
    """분할에 속한 모든 프레임 표를 만든다. 열: cls, label, video, frame, x, y, w, h, zip"""
    data = Path(data)
    source = "Validation" if split == "test" else "Training"
    videos = pd.read_csv(data / "splits" / f"{split}.csv")
    parts = []
    for cls, df in videos.groupby("cls"):
        index = pd.read_csv(data / "crops" / f"{source}_{cls}.csv")
        part = index[index["video"].isin(df["video"])]
        if limit:  # 점검용: 클래스당 영상 수 제한
            part = part[part["video"].isin(part["video"].unique()[:limit])]
        parts.append(part.assign(cls=cls, label=CLASSES.index(cls),
                                 zip=str(data / "crops" / f"{source}_{cls}.zip")))
    return pd.concat(parts, ignore_index=True)


def sample_frames(frames, k, seed):
    """영상마다 최대 k장을 무작위로 고른다. 비슷한 프레임의 반복 학습을 줄인다."""
    shuffled = frames.sample(frac=1, random_state=seed)
    return shuffled[shuffled.groupby("video").cumcount() < k].reset_index(drop=True)


def drop_first(frames, n):
    """영상마다 앞의 n장을 뺀다. 앞 2장은 본 구간보다 약 3초 앞선 장면이다."""
    order = frames.sort_values(["video", "frame"])
    keep = order[order.groupby("video").cumcount() >= n].index
    return frames.loc[frames.index.isin(keep)].reset_index(drop=True)


def class_weights(labels):
    """영상 수의 제곱근에 반비례하는 가중치. 단순 역수는 소수 클래스를 과하게 키운다."""
    counts = np.bincount(labels, minlength=len(CLASSES)).clip(min=1)
    w = 1 / np.sqrt(counts)
    return torch.tensor(w / w.mean(), dtype=torch.float32)


def make_windows(frames, stride):
    """프레임 번호가 200ms 간격(STEPS)으로 이어지는 구간에서 SEQ_LEN 길이의 창을 만든다.

    frames는 (video, frame) 순으로 정렬되어 있어야 한다. 반환: 행 번호 배열 (창 수, SEQ_LEN)
    """
    video = frames["video"].to_numpy()
    number = frames["frame"].to_numpy()
    if len(frames) == 0:
        return np.empty((0, SEQ_LEN), dtype=int)
    breaks = np.flatnonzero((video[1:] != video[:-1]) | ~np.isin(np.diff(number), STEPS)) + 1
    windows = []
    for start, end in zip(np.r_[0, breaks], np.r_[breaks, len(frames)]):
        for s in range(start, end - SEQ_LEN + 1, stride):
            windows.append(np.arange(s, s + SEQ_LEN))
    return np.array(windows, dtype=int).reshape(-1, SEQ_LEN)


class FrameDataset(Dataset):
    """모델 A와 특징 추출용. 이미지 한 장과 라벨을 돌려준다."""

    def __init__(self, frames, train, tf=None):
        self.path = frames["zip"].to_numpy()
        self.name = (frames["video"] + "/" + frames["frame"].astype(str) + ".jpg").to_numpy()
        self.label = frames["label"].to_numpy()
        self.tf = tf or (TRAIN_TF if train else EVAL_TF)
        self.zips = {}  # DataLoader 작업 프로세스마다 따로 연다

    def __len__(self):
        return len(self.name)

    def __getitem__(self, i):
        path = self.path[i]
        if path not in self.zips:
            self.zips[path] = zipfile.ZipFile(path)
        image = Image.open(io.BytesIO(self.zips[path].read(self.name[i]))).convert("RGB")
        return self.tf(image), int(self.label[i])
