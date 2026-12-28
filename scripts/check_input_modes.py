"""모델 C 입력 방식 세 가지(개별 크롭·통합 크롭·전체 이미지)의 학습 전 사전 검증(로컬 CPU, 650 조정 영상).

- 개별(individual): 기존 방식. 프레임마다 박스 중심 정사각형(긴 변 1.2배)을 자른다(clips.py 규칙).
- 통합(unified): 8장 창 안의 박스를 모두 포함하는 합집합 박스를 구하고, 그 긴 변 1.2배 정사각형 하나를
  8장 모두에 같은 위치로 적용한다. 박스가 없는 프레임은 박스를 만들지 않고 같은 영역의 원본을 쓴다.
  정사각형이라 112px로 줄여도 종횡비가 유지되고, 프레임 사이의 위치·크기 변화가 그대로 남는다.
- 전체(full): 원본 프레임 전체를 긴 변 기준으로 줄이고 짧은 변을 검은색으로 채워 112x112로 만든다.

창은 세 방식 모두 clips.py의 5fps 연속 구간에서 4장 간격으로 자른 같은 8장 창을 쓴다.
박스 통계만 계산하고, --sheet를 주면 대표 영상의 세 입력을 이미지로 저장한다.
결과: outputs/input_modes/check.json

사용(저장소 루트, .venv): python scripts/check_input_modes.py "<원본 폴더>" [--sheet <저장 폴더>]
"""
import argparse
import collections
import json
import os
import pickle
import re
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data.clips import LEN, STRIDE, iou, make_clips, runs  # noqa: E402
from src.data.dataset import CLASSES  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)
MARGIN, SIZE = 1.2, 112
MIN_DET = (1, 2, 4, 6, 8)   # 통합 크롭에 필요한 창 안 검출 프레임 수 후보
SHEET_CLS = ("WALKRUN", "TURN", "BODYSHAKE", "HEADING", "TAILING")


def windows(fr, ts):
    """clips.py와 같은 8장 창(프레임 번호 리스트)."""
    return [run[s:s + LEN] for run in runs(fr, ts) for s in range(0, len(run) - LEN + 1, STRIDE)]


def union_square(boxes):
    """(x, y, w, h) 박스들의 합집합을 감싸는 정사각형 (x1, y1, side)."""
    x1 = min(b[0] for b in boxes)
    y1 = min(b[1] for b in boxes)
    x2 = max(b[0] + b[2] for b in boxes)
    y2 = max(b[1] + b[3] for b in boxes)
    side = max(x2 - x1, y2 - y1) * MARGIN
    return (x1 + x2) / 2 - side / 2, (y1 + y2) / 2 - side / 2, side


def contain(gt, sq):
    """정답 박스 면적 중 정사각형 안에 든 비율."""
    x, y, w, h = gt
    ix = max(0.0, min(x + w, sq[0] + sq[2]) - max(x, sq[0]))
    iy = max(0.0, min(y + h, sq[1] + sq[2]) - max(y, sq[1]))
    return ix * iy / (w * h)


def cut(img, sq):
    """정사각형 영역을 잘라 112px로. 화면 밖은 검은색."""
    x1, y1, s = (int(round(v)) for v in sq)
    pad = cv2.copyMakeBorder(img, s, s, s, s, cv2.BORDER_CONSTANT)
    return cv2.resize(pad[y1 + s:y1 + 2 * s, x1 + s:x1 + 2 * s], (SIZE, SIZE), interpolation=cv2.INTER_AREA)


def full(img):
    h, w = img.shape[:2]
    return cut(img, ((w - max(w, h)) / 2, (h - max(w, h)) / 2, max(w, h)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    V = collections.defaultdict(dict)
    for f in F:
        V[(f["cls"], f["video"])][f["frame"]] = f
    names = {}
    for cls in CLASSES:
        with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            for n in z.namelist():
                m = RE.search(n)
                if m and (cls, m[1]) in V:
                    names[(cls, m[1], int(m[2]))] = (n, int(m[3]))

    st = collections.Counter()
    size = collections.defaultdict(list)       # 112px 입력에서 개 긴 변(px)
    cont = collections.defaultdict(list)       # 창별 최소 포함 비율
    vid = collections.defaultdict(set)         # 입력을 하나 이상 만든 영상
    pick = {}
    for k, fr in V.items():
        ts = {n: names[(k[0], k[1], n)][1] for n in fr}
        det = {n: fr[n]["yolo"] if fr[n]["p_yolo"] is not None else None for n in fr}
        ws = windows(fr, ts)
        st["videos"] += 1
        st["windows"] += len(ws)
        if ws:
            vid["full"].add(k)
        if make_clips(det, ts):
            vid["individual_yolo"].add(k)
        for w in ws:
            gts = [fr[n]["gt"] for n in w]
            W, H = fr[w[0]]["size"]
            size["full"].append(np.mean([max(g[2], g[3]) / max(W, H) * SIZE for g in gts]))
            size["individual"].append(SIZE / MARGIN)
            sq = union_square(gts)
            size["unified_gt"].append(np.mean([max(g[2], g[3]) / sq[2] * SIZE for g in gts]))
            if any(det[n] is not None for n in w):
                vid["full_dog_seen"].add(k)
            got = [det[n] for n in w if det[n] is not None]
            wrong = any(iou(det[n], fr[n]["gt"]) < 0.3 for n in w if det[n] is not None)
            for m in MIN_DET:
                if len(got) >= m:
                    sq = union_square(got)
                    c = min(contain(g, sq) for g in gts)
                    vid[f"unified_yolo_m{m}"].add(k)
                    cont[f"m{m}"].append(c)
                    st[f"m{m}_windows"] += 1
                    st[f"m{m}_wrong_obj"] += wrong
                    if m == 4:
                        size["unified_yolo_m4"].append(np.mean([max(g[2], g[3]) / sq[2] * SIZE for g in gts]))
            if k[0] in SHEET_CLS and k[0] not in pick and len(got) == LEN:
                pick[k[0]] = (k, w)
            if wrong and "wrong_obj" not in pick:   # 다른 개·물체를 잡은 예시 1개
                pick["wrong_obj"] = (k, w)

    out = {"videos": st["videos"], "windows": st["windows"],
           "videos_with_input": {m: len(v) for m, v in sorted(vid.items())},
           "dog_long_side_px_112": {m: [round(float(np.percentile(v, q)), 1) for q in (10, 50, 90)] for m, v in size.items()},
           "unified_yolo": {}}
    for m in MIN_DET:
        c = np.array(cont[f"m{m}"])
        out["unified_yolo"][f"min_det_{m}"] = {
            "videos": len(vid[f"unified_yolo_m{m}"]), "windows": st[f"m{m}_windows"],
            "windows_gt_all_frames_inside_0.9": int((c >= 0.9).sum()),
            "windows_gt_all_frames_inside_0.99": int((c >= 0.99).sum()),
            "windows_with_detection_iou_lt_0.3": st[f"m{m}_wrong_obj"]}
    dst = ROOT / "outputs" / "input_modes"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))

    if a.sheet:
        os.makedirs(a.sheet, exist_ok=True)
        for tag, (k, w) in pick.items():
            fr = V[k]
            with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{k[0]}.zip")) as z:
                imgs = [cv2.imdecode(np.frombuffer(z.read(names[(k[0], k[1], n)][0]), np.uint8), cv2.IMREAD_COLOR) for n in w]
            det = [fr[n]["yolo"] for n in w if fr[n]["p_yolo"] is not None]
            uq = union_square(det) if det else union_square([fr[n]["gt"] for n in w])
            rows = []
            for name, f in (("individual", lambda i, n: cut(i, union_square([fr[n]["gt"]]))),
                            ("unified", lambda i, n: cut(i, uq)), ("full", lambda i, n: full(i))):
                rows.append(np.hstack([f(i, n) for i, n in zip(imgs, w)]))
            cv2.imwrite(os.path.join(a.sheet, f"{tag}_{k[1]}.jpg"), cv2.resize(np.vstack(rows), None, fx=2, fy=2,
                                                                             interpolation=cv2.INTER_NEAREST))
        print("sheets", sorted(pick))


if __name__ == "__main__":
    main()
