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


def load_frames(split, data=ROOT / "data", limit=None, crops="crops"):
    """분할에 속한 모든 프레임 표를 만든다. 열: cls, label, video, frame, x, y, w, h, zip

    crops="crops_unified"이면 통합 크롭(src/data/prep_unified.py 결과)을 읽는다. 파일은 분할별(train_·tune_)이고,
    x, y, w, h는 저장 이미지 기준 0~1 정답 박스다.
    """
    data = Path(data)
    source = "Validation" if split == "test" else "Training"
    if crops != "crops":
        source = split
    videos = pd.read_csv(data / "splits" / f"{split}.csv")
    parts = []
    for cls, df in videos.groupby("cls"):
        index = pd.read_csv(data / crops / f"{source}_{cls}.csv")
        part = index[index["video"].isin(df["video"])]
        if limit:  # 점검용: 클래스당 영상 수 제한
            part = part[part["video"].isin(part["video"].unique()[:limit])]
        parts.append(part.assign(cls=cls, label=CLASSES.index(cls),
                                 zip=str(data / crops / f"{source}_{cls}.zip")))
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


CLIP_SIZE = 112
CLIP_MEAN = torch.tensor([0.43216, 0.394666, 0.37645]).view(3, 1, 1, 1)  # Kinetics-400 기준
CLIP_STD = torch.tensor([0.22803, 0.22145, 0.216989]).view(3, 1, 1, 1)


def clip_tensor(images, train, rng=None):
    """224 크롭 PIL 이미지 8장 → (3, 8, 112, 112). 학습 증강은 8장에 같은 값을 쓴다."""
    import torchvision.transforms.functional as TF
    if train:
        i, j, h, w = T.RandomResizedCrop.get_params(images[0], (0.6, 1.0), (0.9, 1.1))
        flip = rng.random() < 0.5
        b, c = rng.uniform(0.7, 1.3), rng.uniform(0.7, 1.3)
    out = []
    for im in images:
        if train:
            im = TF.resized_crop(im, i, j, h, w, [CLIP_SIZE, CLIP_SIZE], antialias=True)
            im = TF.adjust_contrast(TF.adjust_brightness(im, b), c)
            if flip:
                im = TF.hflip(im)
        else:
            im = TF.resize(im, [CLIP_SIZE, CLIP_SIZE], antialias=True)
        out.append(TF.to_tensor(im))
    return (torch.stack(out, 1) - CLIP_MEAN) / CLIP_STD


UNIFIED_MARGIN = 1.2  # 통합 크롭: 8장 박스 합집합 긴 변에 곱하는 여유(개별 크롭과 같은 값)


def unified_square(boxes):
    """(x, y, w, h) 박스들의 합집합을 감싸는 정사각형 (x1, y1, 한 변)."""
    boxes = np.asarray(boxes, dtype=float)
    x1, y1 = boxes[:, 0].min(), boxes[:, 1].min()
    x2, y2 = (boxes[:, 0] + boxes[:, 2]).max(), (boxes[:, 1] + boxes[:, 3]).max()
    side = max(x2 - x1, y2 - y1) * UNIFIED_MARGIN
    return (x1 + x2) / 2 - side / 2, (y1 + y2) / 2 - side / 2, side


def unified_clip(images, boxes):
    """원본 PIL 이미지 8장과 검출 박스들 → 통합 크롭 입력 (3, 8, 112, 112). 평가와 서비스가 같이 쓴다.

    박스 합집합 정사각형을 8장에서 같은 위치로 잘라 224px로 줄인 뒤(학습 크롭과 같은 단계) 112px로 만든다.
    """
    x1, y1, side = unified_square(boxes)
    area = [int(round(v)) for v in (x1, y1, x1 + side, y1 + side)]
    return clip_tensor([im.crop(area).resize((224, 224), Image.BILINEAR) for im in images], train=False)


class ClipDataset(Dataset):
    """모델 C용. windows: (창 수, SEQ_LEN) 행 번호 배열(make_windows 결과).

    unified=True이면 8장 박스 합집합 정사각형 하나로 8장을 같은 위치에서 자른다(통합 크롭).
    """

    def __init__(self, frames, windows, train, seed=0, unified=False):
        self.path = frames["zip"].to_numpy()
        self.name = (frames["video"] + "/" + frames["frame"].astype(str) + ".jpg").to_numpy()
        self.label = frames["label"].to_numpy()
        self.box = frames[["x", "y", "w", "h"]].to_numpy(dtype=float)
        self.windows, self.train, self.seed, self.unified = windows, train, seed, unified
        self.zips = {}

    def __len__(self):
        return len(self.windows)

    def __getitem__(self, k):
        rows = self.windows[k]
        path = self.path[rows[0]]
        if path not in self.zips:
            self.zips[path] = zipfile.ZipFile(path)
        z = self.zips[path]
        images = [Image.open(io.BytesIO(z.read(self.name[r]))).convert("RGB") for r in rows]
        if self.unified:   # 저장 이미지 안에서 이 창의 통합 정사각형을 다시 자른다. 밖은 검은색
            size = images[0].size[0]
            x1, y1, side = unified_square(self.box[rows] * size)
            area = [int(round(v)) for v in (x1, y1, x1 + side, y1 + side)]
            images = [im.crop(area) for im in images]
        rng = np.random.default_rng((self.seed, k)) if self.train else None
        return clip_tensor(images, self.train, rng), int(self.label[rows[0]])
