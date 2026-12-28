"""모델 C(R(2+1)D-18 영상 모델, 5fps 연속 8장·112px) 학습.

조기 종료 없이 정한 에폭 수만큼 학습하고 마지막 체크포인트를 쓴다(조정 세트로 체크포인트를 고르지 않는다).
에폭마다 학습 영상당 연속 창 1개를 무작위로 뽑는다.

속도 측정: python -m src.train.train_c --bench 100
학습:      python -m src.train.train_c
이어하기:  python -m src.train.train_c --resume
정지 창 제외: --exclude outputs/static_filter/train_motion.csv --thr 0.02 (점수가 임계값 미만인 학습 창을 뺀다)
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader

from src.data.dataset import CLASSES, ROOT, ClipDataset, class_weights, load_frames, make_windows
from src.eval.evaluate import save
from src.models.nets import ClipNet, pick_device


def one_per_video(frames, windows, epoch):
    """영상마다 창 1개를 무작위로 고른다."""
    rng = np.random.default_rng(42 + epoch)
    video = frames["video"].to_numpy()[windows[:, 0]]
    order = rng.permutation(len(windows))
    _, first = np.unique(video[order], return_index=True)
    return windows[order[first]]


FOCUS = ["WALKRUN", "TURN", "BODYSHAKE", "HEADING", "TAILING"]


def evaluate_tune(model, tune, windows, device, a, unified):
    """조정 분할 창별 Loss(가중치 없는 CE)와, 영상별 확률 평균의 보류 없는 Top-1 Macro F1·Recall."""
    from sklearn.metrics import f1_score, recall_score
    t0 = time.time()
    loader = DataLoader(ClipDataset(tune, windows, False, unified=unified), 64, num_workers=a.workers,
                        pin_memory=device.type == "cuda", prefetch_factor=a.prefetch)
    model.eval()
    probs, losses = [], []
    with torch.no_grad():
        for x, y in loader:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                logit = model(x)
            losses.append(nn.functional.cross_entropy(logit.float(), y, reduction="sum").item())
            probs.append(logit.float().softmax(1).cpu().numpy())
    model.train()
    probs = np.concatenate(probs)
    video = tune["video"].to_numpy()[windows[:, 0]]
    label = tune["label"].to_numpy()[windows[:, 0]]
    keys, inv = np.unique(video, return_inverse=True)
    vp = np.zeros((len(keys), len(CLASSES)))
    np.add.at(vp, inv, probs)
    vy = np.zeros(len(keys), int)
    vy[inv] = label
    pred = vp.argmax(1)
    rec = recall_score(vy, pred, labels=range(len(CLASSES)), average=None, zero_division=0)
    return {"tune_loss": sum(losses) / len(windows), "tune_macro_f1": float(f1_score(vy, pred, average="macro")),
            "tune_top1": float((pred == vy).mean()), "tune_videos": len(keys),
            "tune_recall": {c: float(rec[CLASSES.index(c)]) for c in FOCUS}, "tune_sec": time.time() - t0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-3, help="분류층 학습률")
    ap.add_argument("--backbone-lr", type=float, default=0.1, help="백본 학습률 배율")
    ap.add_argument("--wd", type=float, default=0.05)
    ap.add_argument("--dropout", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--mem", type=float, default=0.3, help="GPU 메모리 사용 상한 비율")
    ap.add_argument("--out", default=str(ROOT / "models" / "c_r21d"))
    ap.add_argument("--limit", type=int, help="클래스당 영상 수 제한(점검용)")
    ap.add_argument("--no-pretrained", action="store_true", help="점검용: Kinetics 가중치를 받지 않는다")
    ap.add_argument("--bench", type=int, help="이 스텝 수만 돌려 속도를 재고 종료")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--input", choices=["individual", "unified"], default="individual",
                    help="individual: 프레임별 개별 크롭(data/crops), unified: 8장 통합 크롭(data/crops_unified)")
    ap.add_argument("--eval-tune", action="store_true",
                    help="에폭마다 조정 분할(4장 간격 창, 정답 박스)로 Loss·Macro F1·Recall을 재고 최고 Macro F1을 best.pt로 저장")
    ap.add_argument("--data", default=str(ROOT / "data"), help="splits·crops가 있는 폴더(점검용으로 바꿀 수 있음)")
    ap.add_argument("--prefetch", type=int, default=2, help="DataLoader prefetch_factor(/dev/shm 사용량 조절)")
    ap.add_argument("--exclude", help="scripts/static_motion.py가 만든 창별 정지 점수 CSV(cls, video, frame, score)")
    ap.add_argument("--thr", type=float, help="--exclude와 함께: 정지 점수가 이 값 미만인 학습 창을 뺀다")
    a = ap.parse_args()
    a.seed = 42   # 아래 torch.manual_seed와 같은 값(기록용)
    crops = "crops" if a.input == "individual" else "crops_unified"
    unified = a.input == "unified"

    torch.manual_seed(42)
    device = pick_device()
    if device.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(a.mem)
        torch.backends.cudnn.benchmark = True
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    train = load_frames("train", a.data, limit=a.limit, crops=crops).sort_values(["video", "frame"]).reset_index(drop=True)
    windows = make_windows(train, 1)
    if a.exclude:
        sc = pd.read_csv(a.exclude)
        low = set(zip(sc.loc[sc["score"] < a.thr, "video"], sc.loc[sc["score"] < a.thr, "frame"]))
        start_of = zip(train["video"].to_numpy()[windows[:, 0]], train["frame"].to_numpy()[windows[:, 0]])
        keep = np.array([k not in low for k in start_of])
        print(f"정지 창 제외: {(~keep).sum()} / {len(windows)} (임계값 {a.thr})", flush=True)
        windows = windows[keep]
    n_video = len(np.unique(train["video"].to_numpy()[windows[:, 0]]))
    steps = n_video // a.batch
    if steps == 0:
        raise SystemExit("학습 데이터가 배치 크기보다 적음")
    print(f"학습 영상 {train['video'].nunique()} 중 창 있는 영상 {n_video}, 에폭당 {steps}스텝 | {device}", flush=True)

    if a.eval_tune:
        tune = load_frames("tune", a.data, limit=a.limit, crops=crops).sort_values(["video", "frame"]).reset_index(drop=True)
        tune_windows = make_windows(tune, 4)
        print(f"조정 영상 {tune['video'].nunique()}, 창 {len(tune_windows)}", flush=True)

    model = ClipNet(len(CLASSES), pretrained=not a.no_pretrained, dropout=a.dropout).to(device)
    labels = train["label"].to_numpy()[one_per_video(train, windows, 0)[:, 0]]
    loss_fn = nn.CrossEntropyLoss(weight=class_weights(labels).to(device), label_smoothing=0.1)
    lrs = [a.lr * a.backbone_lr, a.lr]
    opt = torch.optim.AdamW([{"params": model.backbone.parameters(), "lr": lrs[0]},
                             {"params": model.head.parameters(), "lr": lrs[1]}], weight_decay=a.wd)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, lrs, total_steps=steps * a.epochs, pct_start=0.1)
    scaler = torch.amp.GradScaler(device.type, enabled=device.type == "cuda")

    start, history = 0, []
    if a.resume:
        c = torch.load(out / "last.pt", map_location=device, weights_only=True)
        model.load_state_dict(c["model"])
        opt.load_state_dict(c["opt"])
        sched.load_state_dict(c["sched"])
        scaler.load_state_dict(c["scaler"])
        start, history = c["epoch"] + 1, c["history"]
        print(f"{start}번째 에폭부터 이어서 학습", flush=True)

    for epoch in range(start, a.epochs):
        data = ClipDataset(train, one_per_video(train, windows, epoch), True, seed=epoch, unified=unified)
        loader = DataLoader(data, a.batch, shuffle=True, drop_last=True, num_workers=a.workers,
                            pin_memory=device.type == "cuda", persistent_workers=False, prefetch_factor=a.prefetch)
        model.train()
        t0, wait, mark, losses = time.time(), 0.0, time.time(), []
        for step, (x, y) in enumerate(loader):
            wait += time.time() - mark
            if a.bench and step == 10:  # 준비 구간은 측정에서 뺀다
                t0, wait = time.time(), 0.0
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                loss = loss_fn(model(x), y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            losses.append(loss.item())
            mark = time.time()
            if a.bench and step + 1 == a.bench:
                sec = time.time() - t0
                per = sec / (step + 1 - 10)
                mem = torch.cuda.max_memory_reserved() / 1e9 if device.type == "cuda" else 0
                print(f"스텝당 {per:.2f}초, 데이터 대기 {wait / sec:.0%}, GPU 메모리 {mem:.1f}GB, "
                      f"에폭당 예상 {steps * per / 60:.1f}분, {a.epochs}에폭 {steps * per * a.epochs / 60:.0f}분")
                return
        history.append({"epoch": epoch, "loss": float(np.mean(losses)), "sec": time.time() - t0, "wait": wait,
                        "lr": [float(v) for v in sched.get_last_lr()]})
        if a.eval_tune:
            history[-1].update(evaluate_tune(model, tune, tune_windows, device, a, unified))
            if history[-1]["tune_macro_f1"] >= max(h["tune_macro_f1"] for h in history):
                torch.save(model.state_dict(), out / "best.pt")   # 기록용. 주 비교는 마지막 에폭(final.pt)
        print(json.dumps(history[-1]), flush=True)
        # 저장 도중 끊겨도 이전 파일이 남도록 임시 파일에 쓴 뒤 바꾼다
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "scaler": scaler.state_dict(), "epoch": epoch, "history": history}, out / "last.tmp")
        (out / "last.tmp").replace(out / "last.pt")
        save(history, out / "history.json")
    torch.save(model.state_dict(), out / "final.pt")
    save(vars(a), out / "args.json")
    print("완료", flush=True)


if __name__ == "__main__":
    main()
