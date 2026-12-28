"""통합 크롭 모델 C를 650 조정 영상에서 평가한다(로컬 CPU). 조정 세트이므로 최종 성능이 아니다.

① 정답 박스 비교(개별 크롭 결과 outputs/clip_eval/c_r21d_gt.pkl과 같은 영상·같은 프레임)
   - gt      : 정답 박스 클립(clips.py 규칙, 4장 간격) 프레임에 정답 박스 합집합 통합 크롭
   - gt_same : 개별 크롭 YOLO 클립이 있던 457영상의 같은 프레임에 정답 박스 통합 크롭
② 서비스 조건(YOLO 박스, 650영상, 판정 불가 포함)
   - yolo4   : 5fps 연속 8장 창(4장 간격) 중 YOLO 검출이 4장 이상인 창만, 검출 박스 합집합으로 통합 크롭.
               박스가 없는 프레임에 박스를 만들지 않고 같은 영역의 원본을 쓴다. 이런 창이 없으면 판정 불가.
   - yolo4_all : 위와 같되 1장 간격(끊기지 않은 모든 8장 구간)
   - yolo4_last: yolo4 + 연속 구간마다 마지막 8장 묶음
   - yolo_same : 개별 크롭 평가와 같은 클립·같은 YOLO 박스(보간 포함)에 통합 크롭(같은 구간 비교. 개별 크롭 C와 체크포인트는 다르다)
크롭 경로: 원본 → 통합 정사각형(긴 변 1.2배) → 224px(BILINEAR) → 112px(antialias) → Kinetics 정규화.
결과: outputs/clip_eval/<이름>.pkl

사용(저장소 루트, .venv): python scripts/eval_unified_650.py "<원본 폴더>" --model models/c_unified/final.pt --name c_unified
"""
import argparse
import collections
import os
import pickle
import re
import sys
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.eval_clip_650 import THREADS  # noqa: E402
from src.data.clips import LEN, MIN_DET, STRIDE, make_clips, pick_windows, runs  # noqa: E402
from src.data.dataset import CLASSES, unified_clip  # noqa: E402
from src.models.nets import ClipNet  # noqa: E402

RE = re.compile(r"([^/]+)/frame_(\d+)_timestamp_(\d+)\.jpg$", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--model", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--limit", type=int, help="점검용: 클래스당 영상 수")
    a = ap.parse_args()
    torch.set_num_threads(THREADS)
    net = ClipNet(len(CLASSES), pretrained=False)
    net.load_state_dict(torch.load(a.model, map_location="cpu", weights_only=True))
    net.eval()
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    V = collections.defaultdict(dict)
    for f in F:
        V[(f["cls"], f["video"])][f["frame"]] = f

    def run(x):
        with torch.inference_mode():
            return net(x[None]).softmax(1)[0].numpy()

    rows, t0, n_clip = {}, time.perf_counter(), 0
    sec, n_win = collections.defaultdict(float), collections.Counter()
    for cls in CLASSES:
        with zipfile.ZipFile(os.path.join(a.root, "Training", "DOG", f"[원천]{cls}.zip")) as z:
            names = {}
            for n in z.namelist():
                m = RE.search(n)
                if m and (cls, m[1]) in V:
                    names[(m[1], int(m[2]))] = (n, int(m[3]))
            for k in [k for k in V if k[0] == cls][:a.limit]:
                fr = V[k]
                ts = {n: names[(k[1], n)][1] for n in fr}
                det = {n: fr[n]["yolo"] if fr[n]["p_yolo"] is not None else None for n in fr}
                gt_w = [[n for n, _ in c] for c in make_clips({n: fr[n]["gt"] for n in fr}, ts)]
                same_c = make_clips(det, ts)   # 개별 크롭 평가와 같은 클립(보간 박스 포함)
                same_w = [[n for n, _ in c] for c in same_c]
                def yolo_windows(step):
                    return [w for r in runs(fr, ts) for w in (r[s:s + LEN] for s in range(0, len(r) - LEN + 1, step))
                            if sum(det[n] is not None for n in w) >= MIN_DET]
                yolo_w = yolo_windows(STRIDE)
                all_w = yolo_windows(1)   # 비교용: 끊기지 않은 모든 8장 구간(1장 간격)
                # ⑤: 4장 간격 묶음 + 각 연속 구간의 마지막 8장 묶음(서비스와 같은 공용 함수)
                last_w = [[n for n, *_ in w] for w in pick_windows((n, ts[n], det[n], None) for n in sorted(fr))]
                need = {n for w in gt_w + same_w + all_w for n in w}
                t1 = time.perf_counter()
                img = {n: Image.fromarray(cv2.cvtColor(cv2.imdecode(np.frombuffer(z.read(names[(k[1], n)][0]), np.uint8),
                                                                    cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)) for n in need}
                sec["decode"] += time.perf_counter() - t1
                same_b = {tuple(w): [b for _, b in c] for w, c in zip(same_w, same_c)}
                ws = {"gt": (gt_w, "gt"), "gt_same": (same_w, "gt"), "yolo_same": (same_w, "same"),
                      "yolo4": (yolo_w, "yolo"), "yolo4_all": (all_w, "yolo"), "yolo4_last": (last_w, "yolo")}

                def boxes(w, src):
                    if src == "gt":
                        return [fr[n]["gt"] for n in w]
                    if src == "same":
                        return same_b[tuple(w)]
                    return [det[n] for n in w if det[n] is not None]
                r = {}
                for v, (wl, src) in ws.items():
                    t1 = time.perf_counter()
                    r[v] = [run(unified_clip([img[n] for n in w], boxes(w, src))) for w in wl]
                    sec[v] += time.perf_counter() - t1
                    n_win[v] += len(wl)
                n_clip += sum(len(p) for p in r.values())
                rows[k] = {v: (np.mean(p, 0) if p else None) for v, p in r.items()}
                rows[k]["n_yolo4"] = len(yolo_w)
                rows[k]["n_yolo4_all"] = len(all_w)
        print(cls, len(rows), f"{time.perf_counter() - t0:.0f}s", flush=True)
    total = time.perf_counter() - t0
    out = ROOT / "outputs" / "clip_eval" / f"{a.name}.pkl"
    out.write_bytes(pickle.dumps({"rows": rows, "sec": total, "sec_by": dict(sec), "windows": dict(n_win),
                                  "clips": n_clip, "min_det": MIN_DET}))
    print("saved", out, f"전체 {total:.0f}초, 디코딩 {sec['decode']:.0f}초",
          {v: f"{n_win[v]}창 {sec[v]:.0f}초" for v in n_win})


if __name__ == "__main__":
    main()
