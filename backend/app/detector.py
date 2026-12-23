"""반려견 영역 검출.

YOLO11n(COCO 사전학습)을 320 입력 ONNX로 바꿔 onnxruntime으로 돌린다(AGPL-3.0).
4종 비교(scripts/bench_detectors.py)에서 정확도는 가장 높고 CPU 사용은 가장 적었다.
실내 소형견을 고양이·곰 인형 등으로 자주 착각하므로, 아래 동물 종류로 나온 박스는 모두 반려견 위치로 쓴다.
반려견이 없으면 None을 돌려주고, 그 구간은 '미검출'로 기록된다.
모델 파일 만들기: models/detectors에서 `yolo export model=yolo11n.pt format=onnx imgsz=320`
"""
import ast
import threading

import cv2
import numpy as np

from . import config

ANIMALS = ["dog", "cat", "teddy bear", "sheep", "bear", "horse", "cow"]
SIZE, SCORE = 320, 0.25  # 벤치마크와 같은 기준

_sess, _ids, _lock = None, None, threading.Lock()


def _load():
    global _sess, _ids
    with _lock:
        if _sess is None:
            import onnxruntime as ort
            s = ort.InferenceSession(str(config.DETECTOR_WEIGHTS), providers=["CPUExecutionProvider"])
            names = ast.literal_eval(s.get_modelmeta().custom_metadata_map["names"])
            _ids = np.array([k for k, v in names.items() if v in ANIMALS])
            _sess = s
    return _sess, _ids


def _letterbox(frame):
    """비율을 지키며 320×320에 맞추고 남는 곳은 회색(114)으로 채운다(ultralytics와 같은 방식)."""
    h, w = frame.shape[:2]
    r = min(SIZE / h, SIZE / w)
    nw, nh = round(w * r), round(h * r)
    dw, dh = (SIZE - nw) / 2, (SIZE - nh) / 2
    top, left = round(dh - 0.1), round(dw - 0.1)
    img = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
    img = cv2.copyMakeBorder(img, top, SIZE - nh - top, left, SIZE - nw - left, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    x = img[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255  # BGR→RGB, NCHW
    return np.ascontiguousarray(x), r, left, top


def _yolo(frame):
    sess, ids = _load()
    x, r, left, top = _letterbox(frame)
    out = sess.run(None, {"images": x})[0][0]  # (84, 2100): cx, cy, w, h + 클래스 80개 점수
    scores = out[4:][ids].max(0)
    keep = scores >= SCORE
    if not keep.any():
        return None
    cx, cy, bw, bh = out[:4, keep]
    s = scores[keep]
    # 가장 높은 점수의 박스만 쓰므로 NMS를 거쳐도 결과가 같다
    i = int(s.argmax())
    h, w = frame.shape[:2]
    x1 = np.clip((cx[i] - bw[i] / 2 - left) / r, 0, w)
    y1 = np.clip((cy[i] - bh[i] / 2 - top) / r, 0, h)
    x2 = np.clip((cx[i] + bw[i] / 2 - left) / r, 0, w)
    y2 = np.clip((cy[i] + bh[i] / 2 - top) / r, 0, h)
    return float(x1), float(y1), float(x2 - x1), float(y2 - y1)


def detect(frame):
    """frame: BGR 배열. 반환: (x, y, w, h) 또는 None"""
    if NAME == "full-frame":  # 테스트용: 화면 전체를 반려견 영역으로 본다
        h, w = frame.shape[:2]
        return 0, 0, w, h
    return _yolo(frame)


NAME = "full-frame" if config.DETECTOR == "full" else "yolo11n-onnx-320"
