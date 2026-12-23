"""영상 단위 평가. 라벨이 영상 단위이므로 프레임·창의 확률을 영상별로 평균해 채점한다."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

from src.data.dataset import CLASSES


def to_video(videos, labels, probs):
    """행 단위 확률을 영상별 평균 확률로 합친다. 반환: 영상 이름, 라벨, 확률"""
    codes, names = pd.factorize(np.asarray(videos))
    total = np.zeros((len(names), probs.shape[1]))
    np.add.at(total, codes, probs)
    label = np.zeros(len(names), dtype=int)
    label[codes] = labels
    return names, label, total / np.bincount(codes)[:, None]


def score(label, prob):
    pred = prob.argmax(1)
    ids = list(range(len(CLASSES)))
    p, r, f, n = precision_recall_fscore_support(label, pred, labels=ids, average=None, zero_division=0)
    return {
        "videos": int(len(label)),
        "accuracy": float(accuracy_score(label, pred)),
        "macro_f1": float(f1_score(label, pred, labels=ids, average="macro", zero_division=0)),
        "per_class": {c: {"precision": float(p[i]), "recall": float(r[i]), "f1": float(f[i]), "videos": int(n[i])}
                      for i, c in enumerate(CLASSES)},
        "confusion_matrix": confusion_matrix(label, pred, labels=ids).tolist(),
    }


def save(result, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
