"""AI Hub 정답 관절 좌표로 소규모 ST-GCN을 CPU에서 학습해, 관절 기반 행동 분류의 가능성을 확인한다.

정답 관절을 쓰므로 실제 Pose Estimation을 포함한 서비스 성능이 아니다.

- 관절 15개의 명칭은 AI Hub 공식 어노테이션 표를 따른다(1 코점 … 15 꼬리 끝점).
- AI Hub는 관절 연결(그래프)을 정의하지 않는다. EDGES는 해부학적 연결로 정한 이 프로젝트의 설계 가정이다.
- 학습: Training 분할(data/splits/train.csv)의 이미지가 있는 프레임(크롭 CSV에 있는 프레임)만 쓴다.
  JSON에만 있고 원천 이미지가 없는 프레임은 쓰지 않고 개수만 센다.
- 입력: 5fps 연속 8장 창(make_windows, 모델 C와 같은 규칙). 좌표는 창 안 정답 박스 합집합의 중심을 빼고
  긴 변으로 나눠, 창 안의 위치·방향·크기 변화를 보존한다. 채널은 x, y, 속도 x, 속도 y, 유효 마스크(5개).
  빠진 관절은 0과 마스크 0으로 두고, 속도는 앞뒤 둘 다 있을 때만 계산한다.
- 평가: 650 조정 영상, 4장 간격 창의 확률 평균, 보류 0.4(eval_clip_650.score). 창이 없으면 판정 불가.
결과: outputs/stgcn/ (kp_v2.pkl 관절 캐시, model.pt, history.json, eval.pkl)

사용(저장소 루트, .venv): python scripts/stgcn_probe.py "<원본 폴더>" [--bench 20] [--epochs 30]
"""
import argparse
import collections
import json
import os
import pickle
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.eval_clip_650 import score  # noqa: E402
from src.data.dataset import CLASSES, class_weights, load_frames, make_windows  # noqa: E402

OUT = ROOT / "outputs" / "stgcn"
J = 15
# 0부터 센 관절 번호. 1 코점 2 이마점 3 입꼬리점 4 아래 입술점 5 목점 6·7 오른·왼 앞다리 시작점
# 8·9 오른·왼 앞발목점 10·11 오른·왼 대퇴골점 12·13 오른·왼 뒷발목점 14 꼬리 시작점 15 꼬리 끝점
EDGES = [(1, 2), (1, 3), (3, 4), (2, 5), (5, 6), (5, 7), (6, 8), (7, 9), (5, 14),
         (14, 10), (14, 11), (10, 12), (11, 13), (14, 15)]
FLIP = [0, 1, 2, 3, 4, 6, 5, 8, 7, 10, 9, 12, 11, 13, 14]   # 좌우 반전 시 오른쪽↔왼쪽 관절 교환
THREADS = 4


def adjacency():
    A = np.eye(J, dtype=np.float32)
    for a, b in EDGES:
        A[a - 1, b - 1] = A[b - 1, a - 1] = 1
    d = A.sum(1) ** -0.5
    return torch.tensor(d[:, None] * A * d[None])


def extract(root):
    """Training 라벨 zip에서 학습 분할과 650 조정 영상의 관절·박스를 읽는다."""
    train = set(load_frames("train")["video"])
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    tune = {(f["cls"], f["video"]) for f in F}
    tune_name = {v: c for c, v in tune}
    kp, st = {}, collections.Counter()
    for cls in CLASSES:
        with zipfile.ZipFile(os.path.join(root, "Training", "DOG", f"[라벨]{cls}.zip")) as z:
            for n in z.namelist():
                if not n.endswith(".json"):
                    continue
                base = os.path.basename(n)[:-5]                    # 20201025_dog-turn-000089.mp4
                short = re.sub(r"\.mp4$", "", re.sub(r"^\d+_", "", base))   # dog-turn-000089
                key = base if base in train else (("tune", cls, short) if tune_name.get(short) == cls else None)
                if key is None:
                    continue
                d = json.loads(z.read(n).decode("utf-8-sig"))
                fr = {}
                for a in d["annotations"]:
                    p = np.full((J, 2), np.nan, np.float32)
                    for i in range(J):
                        v = (a.get("keypoints") or {}).get(str(i + 1))
                        if v:
                            p[i] = v["x"], v["y"]
                    b = a["bounding_box"]
                    fr[a["frame_number"]] = (p, (b["x"], b["y"], b["width"], b["height"]))
                kp[key] = fr
                st["json_videos"] += 1
                st["json_frames"] += len(fr)
    return kp, st


def window_feature(frames):
    """frames: [(관절 (15,2), 박스)] 8개 → (5, 8, 15)."""
    p = np.stack([f[0] for f in frames])
    bs = np.array([f[1] for f in frames], np.float32)
    x1, y1 = bs[:, 0].min(), bs[:, 1].min()
    x2, y2 = (bs[:, 0] + bs[:, 2]).max(), (bs[:, 1] + bs[:, 3]).max()
    side = max(x2 - x1, y2 - y1, 1.0)
    xy = (p - [(x1 + x2) / 2, (y1 + y2) / 2]) / side
    m = ~np.isnan(xy[..., 0])
    xy = np.nan_to_num(xy)
    v = np.zeros_like(xy)
    both = m[1:] & m[:-1]
    v[1:] = (xy[1:] - xy[:-1]) * both[..., None]
    return np.concatenate([xy, v, m[..., None].astype(np.float32)], -1).transpose(2, 0, 1).astype(np.float32)


class Block(nn.Module):
    def __init__(self, cin, cout, A, stride=1):
        super().__init__()
        self.register_buffer("A", A)
        self.gcn = nn.Conv2d(cin, cout, 1)
        self.tcn = nn.Sequential(nn.BatchNorm2d(cout), nn.ReLU(), nn.Conv2d(cout, cout, (3, 1), (stride, 1), (1, 0)),
                                 nn.BatchNorm2d(cout), nn.Dropout(0.1))
        self.res = nn.Identity() if cin == cout and stride == 1 else nn.Sequential(
            nn.Conv2d(cin, cout, 1, (stride, 1)), nn.BatchNorm2d(cout))
        self.relu = nn.ReLU()

    def forward(self, x):   # (N, C, T, V)
        y = torch.einsum("nctv,vw->nctw", self.gcn(x), self.A)
        return self.relu(self.tcn(y) + self.res(x))


class STGCN(nn.Module):
    def __init__(self, n_cls, cin=5):
        super().__init__()
        A = adjacency()
        self.bn = nn.BatchNorm1d(cin * J)
        self.blocks = nn.Sequential(Block(cin, 64, A), Block(64, 64, A), Block(64, 128, A, 2), Block(128, 128, A))
        self.fc = nn.Sequential(nn.Dropout(0.5), nn.Linear(128, n_cls))

    def forward(self, x):
        n, c, t, v = x.shape
        x = self.bn(x.permute(0, 1, 3, 2).reshape(n, c * v, t)).reshape(n, c, v, t).permute(0, 1, 3, 2)
        return self.fc(self.blocks(x).mean((2, 3)))


def augment(x, rng):
    """좌우 반전(관절 교환 포함)과 크기 ±10%. 8장 전체에 같은 값."""
    x = x.copy()
    if rng.random() < 0.5:
        x = x[:, :, FLIP]
        x[[0, 2]] *= -1
    x[:4] *= rng.uniform(0.9, 1.1)
    return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--bench", type=int, help="배치 수만 돌려 에폭 시간을 예상한다")
    a = ap.parse_args()
    torch.set_num_threads(THREADS)
    torch.manual_seed(0)
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "kp_v2.pkl"   # kp.pkl은 조정 영상 이름 매칭 버그가 있던 첫 캐시
    if cache.exists():
        kp, st = pickle.loads(cache.read_bytes())
    else:
        t0 = time.perf_counter()
        kp, st = extract(a.root)
        st["extract_sec"] = round(time.perf_counter() - t0)
        cache.write_bytes(pickle.dumps((kp, st)))

    # 학습 창: 이미지가 있는 프레임(크롭 CSV)만으로 모델 C와 같은 창을 만든다
    train = load_frames("train").sort_values(["video", "frame"]).reset_index(drop=True)
    have = np.array([v in kp and f in kp[v] for v, f in zip(train["video"], train["frame"])])
    st["train_image_frames"] = len(train)
    st["train_image_frames_with_json"] = int(have.sum())
    st["json_only_frames_train"] = sum(len(kp[v]) for v in set(train["video"]) if v in kp) - int(have.sum())
    train = train[have].reset_index(drop=True)
    win = make_windows(train, 1)
    vids, fnum, lab = train["video"].to_numpy(), train["frame"].to_numpy(), train["label"].to_numpy()
    X = np.stack([window_feature([kp[vids[r]][fnum[r]] for r in w]) for w in win])
    y, wv = lab[win[:, 0]], vids[win[:, 0]]
    st["train_windows"], st["train_videos"] = len(win), len(set(wv))
    st["train_joint_visible"] = float(X[:, 4].mean())
    print(json.dumps(st, ensure_ascii=False))

    net = STGCN(len(CLASSES))
    first = {v: i for i, v in enumerate(wv)}
    loss_fn = nn.CrossEntropyLoss(weight=class_weights(y[list(first.values())]), label_smoothing=0.1)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=0.05)
    n_per_epoch, bs = len(first), 256
    steps = (n_per_epoch + bs - 1) // bs
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 1e-3, total_steps=steps * a.epochs)
    hist = []
    for ep in range(a.epochs):
        rng = np.random.default_rng((0, ep))
        order = rng.permutation(len(win))
        pick = np.array(list({wv[i]: i for i in order}.values()))   # 영상당 창 1개
        pick = rng.permutation(pick)
        net.train()
        t0, tot = time.perf_counter(), 0.0
        for s in range(steps):
            idx = pick[s * bs:(s + 1) * bs]
            xb = torch.tensor(np.stack([augment(X[i], rng) for i in idx]))
            loss = loss_fn(net(xb), torch.tensor(y[idx]))
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tot += loss.item() * len(idx)
            if a.bench and s + 1 == a.bench:
                sec = time.perf_counter() - t0
                print(f"bench {a.bench}배치 {sec:.1f}s → 1에폭 예상 {sec / a.bench * steps:.0f}s ({steps}배치), "
                      f"{a.epochs}에폭 예상 {sec / a.bench * steps * a.epochs / 60:.1f}분")
                return
        hist.append({"epoch": ep, "loss": tot / len(pick), "sec": time.perf_counter() - t0})
        print(hist[-1], flush=True)
    torch.save(net.state_dict(), OUT / "model.pt")
    (OUT / "history.json").write_text(json.dumps({"stats": st, "history": hist, "edges": EDGES}, ensure_ascii=False))

    # 650 조정 영상 평가
    F = pickle.loads((ROOT / "outputs" / "behavior_analysis" / "frames.pkl").read_bytes())
    tv = sorted({(f["cls"], f["video"]) for f in F})
    img = collections.defaultdict(set)   # 원천 이미지가 있는 조정 프레임
    for f in F:
        img[f["video"]].add(f["frame"])
    rows = [(c, v, n) for c, v in tv for n in sorted(kp.get(("tune", c, v), {})) if n in img[v]]
    df = pd.DataFrame(rows, columns=["cls", "video", "frame"]).sort_values(["video", "frame"]).reset_index(drop=True)
    tw = make_windows(df, 4)
    net.eval()
    probs = collections.defaultdict(list)
    t0 = time.perf_counter()
    with torch.inference_mode():
        for w in tw:
            c, v = df.loc[w[0], "cls"], df.loc[w[0], "video"]
            x = window_feature([kp[("tune", c, v)][n] for n in df.loc[w, "frame"]])
            probs[(c, v)].append(net(torch.tensor(x[None])).softmax(1)[0].numpy())
    sec_per_window = (time.perf_counter() - t0) / max(len(tw), 1)
    P = [np.mean(probs[k], 0) if k in probs else None for k in tv]
    yt = np.array([CLASSES.index(c) for c, _ in tv])
    r = score(yt, P, "ST-GCN 정답 관절")
    (OUT / "eval.pkl").write_bytes(pickle.dumps({"keys": tv, "probs": P, "score": r, "windows": len(tw),
                                                 "cpu_ms_per_window": sec_per_window * 1000}))
    print(f"창 {len(tw)}개, 창당 CPU {sec_per_window * 1000:.2f}ms")


if __name__ == "__main__":
    main()
