"""영상 → 5fps 프레임 → 반려견 크롭 → 행동 모델 → 2초 단위 행동 기록.

기본(HONJA_MODEL=clip)은 통합 크롭 R(2+1)D-18이 8장 클립 단위로 판정한다. HONJA_MODEL=areg이면 모델 A가 프레임 단위로 판정한다.
"""
import threading

import cv2
import numpy as np
import torch
from PIL import Image

from src.data.clips import pick_windows
from src.data.dataset import CLASSES, EVAL_TF, unified_clip
from src.models.nets import ClipNet, FrameNet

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
        out.append(_row(k, p[~np.isnan(p).any(1)], duration))
    return out


_clip_model = None


def clip_model():
    global _clip_model
    with _lock:
        if _clip_model is None:
            m = ClipNet(len(CLASSES), pretrained=False)
            m.load_state_dict(torch.load(config.CLIP_WEIGHTS, map_location="cpu", weights_only=True))
            _clip_model = m.eval()
    return _clip_model


def clip_probs(path, progress=lambda p: None):
    """통합 크롭 모델(⑤). 반환: 시각 배열, 클립 목록 [(첫 장 시각, 마지막 장 시각, 13종 확률)].

    창 고르기와 크롭은 평가(scripts/eval_unified_650.py)와 같은 공용 함수를 쓴다.
    영상 전체 프레임을 쌓지 않고, pick_windows가 들고 있는 최근 8장만 메모리에 둔다.
    """
    net, times, out = clip_model(), [], []

    def frames():
        for t, frame, done in sample(path):
            times.append(t)
            box = detector.detect(frame)
            rgb = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            yield len(times) - 1, round(t * 1000), box, (t, rgb, done)

    for w in pick_windows(frames()):
        x = unified_clip([it[3][1] for it in w], [it[2] for it in w if it[2] is not None])
        with torch.inference_mode():
            p = net(x[None]).softmax(1)[0].numpy()
        out.append((w[0][3][0], w[-1][3][0], p))
        progress(w[-1][3][2])
    return np.array(times), out


def clip_windows(clips, duration):
    """클립 가운데 시각이 속한 2초 칸에 클립을 넣고, 칸마다 13종 확률을 평균한다.

    클립이 없는 칸은 판정 불가(missing), 평균의 최고 확률이 기준 미만이면 판단 보류다.
    """
    n = max(1, int(np.ceil(duration / config.WINDOW_SEC)))
    slot = {k: [] for k in range(n)}
    for start, end, p in clips:
        slot[min(int((start + end) / 2 // config.WINDOW_SEC), n - 1)].append(p)
    return [_row(k, np.array(slot[k]), duration) for k in range(n)]


def _row(k, p, duration):
    start, end = k * config.WINDOW_SEC, min((k + 1) * config.WINDOW_SEC, duration)
    if len(p) == 0:
        return dict(idx=k, start=start, end=end, label=None, prob=None, top3=[], hold=False, kind="missing")
    m = p.mean(0)
    top = np.argsort(m)[::-1][:3]
    return dict(idx=k, start=start, end=end, label=int(top[0]), prob=float(m[top[0]]),
                top3=[[int(c), round(float(m[c]), 4)] for c in top],
                hold=bool(m[top[0]] < config.HOLD_THRESHOLD), kind="analyze")


def analyze(path, progress=lambda p: None):
    if config.MODEL == "clip":
        times, clips = clip_probs(path, progress)
        duration = float(times[-1] + 1 / config.FPS)
        return duration, clip_windows(clips, duration)
    times, probs = frame_probs(path, progress)
    duration = float(times[-1] + 1 / config.FPS)
    return duration, windows(times, probs, duration)
