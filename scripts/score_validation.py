"""Validation 최종 평가 채점(eval_validation.py 결과). 650 조정 평가와 같은 score 함수(보류 0.4)를 쓴다.

Validation은 클래스별 영상 수가 다르다(MOUNTING 52 ~ BODYLOWER 761). 전체 정답률은 많은 클래스의 영향을 크게 받으므로
Macro F1과 클래스별 정답률을 함께 본다.
사용(저장소 루트, .venv): python scripts/score_validation.py
"""
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.eval_clip_650 import HOLD, score  # noqa: E402
from src.data.dataset import CLASSES  # noqa: E402


def main():
    y, pc, pa = [], [], []
    for c in CLASSES:
        rows = pickle.loads((ROOT / "outputs" / "validation_eval" / f"{c}.pkl").read_bytes())
        for r in rows.values():
            y.append(CLASSES.index(c))
            pc.append(r["clip"])
            pa.append(r["areg"])
    y = np.array(y)
    print(f"Validation 영상 {len(y)}, 보류 기준 {HOLD}")
    res = {"⑤ 통합 크롭 R(2+1)D-18": score(y, pc, "⑤ 통합 크롭 R(2+1)D-18"),
           "a_reg (참고)": score(y, pa, "a_reg (참고)")}
    print("\n클래스별 정답/영상 수 (⑤ | a_reg)")
    for i, c in enumerate(CLASSES):
        m = y == i
        ok = [sum(1 for p, t in zip(np.array(ps, dtype=object)[m], y[m]) if p is not None and p.max() >= HOLD and p.argmax() == t)
              for ps in (pc, pa)]
        print(f"{c:12s} {ok[0]:4d} | {ok[1]:4d} / {m.sum()}")
    (ROOT / "outputs" / "validation_eval" / "score.pkl").write_bytes(pickle.dumps(res))


if __name__ == "__main__":
    main()
