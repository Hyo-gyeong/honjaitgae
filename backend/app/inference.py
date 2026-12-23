"""영상 → 5fps 프레임 → 반려견 크롭 → 모델 A → 2초 단위 행동 기록."""
import threading

import cv2
import numpy as np
import torch
from PIL import Image

from src.data.dataset import CLASSES, EVAL_TF
from src.models.nets import FrameNet

from . import config, detector

SIZE, MARGIN, BATCH = 224, 1.2, 64  # 크롭 방식은 학습 전처리(src/data/preprocess.py)와 같다

_model, _lock = None, threading.Lock()


def model():
    global _model
    with _lock:
        if _model is None:
            m = FrameNet(len(CLASSES), pretrained=False)
            m.load_state_dict(torch.load(config.WEIGHTS, map_location="cpu", weights_only=True))
            _model = m.eval()
    return _model


def sample(path):
    """영상에서 1/FPS초마다 한 장씩 (초, BGR 프레임)을 꺼낸다."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("영상을 열 수 없습니다. MP4 파일인지 확인하세요.")
    src = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    i, nxt = 0, 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = i / src
            i += 1
            if t + 1e-6 >= nxt:
                yield t, frame, (i / total if total else 0.0)
                nxt += 1 / config.FPS
    finally:
        cap.release()
    if i == 0:
        raise ValueError("영상에서 프레임을 읽지 못했습니다.")


def crop(frame, box):
    """bbox 중심의 정사각형을 잘라 224px로 만든다. 화면 밖은 검은색이 된다."""
    x, y, w, h = box
    side = max(w, h) * MARGIN
    cx, cy = x + w / 2, y + h / 2
    im = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    area = [int(round(v)) for v in (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)]
    return EVAL_TF(im.crop(area).resize((SIZE, SIZE), Image.BILINEAR))


def frame_probs(path, progress=lambda p: None):
    """반환: 시각 배열, 확률 배열(N, 13). 반려견이 없는 프레임의 확률은 NaN이다."""
    net, times, probs, batch, idx = model(), [], [], [], []

    def flush():
        with torch.inference_mode():
            p = net(torch.stack(batch)).softmax(1).numpy()
        for j, row in zip(idx, p):
            probs[j] = row
        batch.clear()
        idx.clear()

    for t, frame, done in sample(path):
        times.append(t)
        probs.append(np.full(len(CLASSES), np.nan, dtype=np.float32))
        box = detector.detect(frame)
        if box is not None:
            batch.append(crop(frame, box))
            idx.append(len(probs) - 1)
        if len(batch) == BATCH:
            flush()
            progress(done)
    if batch:
        flush()
    return np.array(times), np.array(probs)


def windows(times, probs, duration):
    """2초 칸마다 프레임 확률을 평균해 행동 기록을 만든다."""
    n = max(1, int(np.ceil(duration / config.WINDOW_SEC)))
    slot = np.minimum((times // config.WINDOW_SEC).astype(int), n - 1)
    out = []
    for k in range(n):
        p = probs[slot == k]
        p = p[~np.isnan(p).any(1)]
        start, end = k * config.WINDOW_SEC, min((k + 1) * config.WINDOW_SEC, duration)
        if len(p) == 0:
            out.append(dict(idx=k, start=start, end=end, label=None, prob=None, top3=[], hold=False, kind="missing"))
            continue
        m = p.mean(0)
        top = np.argsort(m)[::-1][:3]
        out.append(dict(idx=k, start=start, end=end, label=int(top[0]), prob=float(m[top[0]]),
                        top3=[[int(c), round(float(m[c]), 4)] for c in top],
                        hold=bool(m[top[0]] < config.HOLD_THRESHOLD), kind="analyze"))
    return out


def analyze(path, progress=lambda p: None):
    times, probs = frame_probs(path, progress)
    duration = float(times[-1] + 1 / config.FPS)
    return duration, windows(times, probs, duration)
