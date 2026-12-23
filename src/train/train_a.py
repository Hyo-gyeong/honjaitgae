"""모델 A(ResNet18 단일 프레임) 학습.

공유 GPU를 아끼기 위해 영상당 일부 프레임만 쓰고, 에폭마다 저장해 이어서 학습할 수 있다.

속도 측정: python -m src.train.train_a --bench 200
학습:      python -m src.train.train_a
이어하기:  python -m src.train.train_a --resume
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader

from src.data.dataset import CLASSES, ROOT, STRONG_TF, FrameDataset, class_weights, drop_first, load_frames, sample_frames
from src.eval.evaluate import save, score, to_video
from src.models.nets import FrameNet, pick_device


def predict(model, frames, device, batch, workers):
    """프레임별 확률을 계산한다."""
    model.eval()
    loader = DataLoader(FrameDataset(frames, False), batch, num_workers=workers, pin_memory=device.type == "cuda")
    out = []
    with torch.inference_mode(), torch.autocast(device.type, enabled=device.type == "cuda"):
        for x, _ in loader:
            out.append(model(x.to(device, non_blocking=True)).float().softmax(1).cpu())
    return torch.cat(out).numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--patience", type=int, default=2)
    ap.add_argument("--frames", type=int, default=6, help="에폭마다 영상당 사용할 프레임 수")
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--backbone-lr", type=float, default=1.0, help="백본 학습률 배율 (분류기는 --lr 그대로)")
    ap.add_argument("--wd", type=float, default=0.05, help="Weight Decay")
    ap.add_argument("--dropout", type=float, default=0.3)
    ap.add_argument("--freeze", type=int, default=0, help="고정할 앞쪽 단계 수 (0~2)")
    ap.add_argument("--aug", choices=["base", "strong"], default="base")
    ap.add_argument("--skip-first", type=int, default=0, help="학습에서 영상마다 뺄 앞쪽 프레임 수")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--mem", type=float, default=0.2, help="GPU 메모리 사용 상한 비율")
    ap.add_argument("--out", default=str(ROOT / "models" / "a"))
    ap.add_argument("--limit", type=int, help="클래스당 영상 수 제한(점검용)")
    ap.add_argument("--bench", type=int, help="이 스텝 수만 돌려 속도를 재고 종료")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()

    torch.manual_seed(42)
    device = pick_device()
    if device.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(a.mem)
        torch.backends.cudnn.benchmark = True
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    train, tune = load_frames("train", limit=a.limit), load_frames("tune", limit=a.limit)
    if a.skip_first:  # 학습에서만 뺀다. 조정 세트 채점 조건은 그대로 둔다
        train = drop_first(train, a.skip_first)
    tune = sample_frames(tune, a.frames, 0)  # 조정 세트는 매번 같은 프레임으로 채점
    steps = len(sample_frames(train, a.frames, 0)) // a.batch
    if steps == 0:
        raise SystemExit("학습 데이터가 배치 크기보다 적음")
    print(f"학습 영상 {train['video'].nunique()}, 에폭당 {steps}스텝 | 조정 이미지 {len(tune)} | {device}", flush=True)

    model = FrameNet(len(CLASSES), dropout=a.dropout).to(device)
    model.freeze(a.freeze)
    weight = class_weights(train.drop_duplicates("video")["label"].to_numpy()).to(device)
    loss_fn = nn.CrossEntropyLoss(weight=weight, label_smoothing=0.1)
    trainable = lambda m: [p for p in m.parameters() if p.requires_grad]
    lrs = [a.lr * a.backbone_lr, a.lr]
    opt = torch.optim.AdamW([{"params": trainable(model.backbone), "lr": lrs[0]},
                             {"params": trainable(model.head), "lr": lrs[1]}], weight_decay=a.wd)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, lrs, total_steps=steps * a.epochs, pct_start=0.1)
    scaler = torch.amp.GradScaler(device.type, enabled=device.type == "cuda")

    start, best, bad, history = 0, -1.0, 0, []
    if a.resume:
        c = torch.load(out / "last.pt", map_location=device, weights_only=True)
        model.load_state_dict(c["model"]); opt.load_state_dict(c["opt"])
        sched.load_state_dict(c["sched"]); scaler.load_state_dict(c["scaler"])
        start, best, bad, history = c["epoch"] + 1, c["best"], c["bad"], c["history"]
        print(f"{start}번째 에폭부터 이어서 학습", flush=True)

    for epoch in range(start, a.epochs):
        if bad >= a.patience:
            break
        # 에폭마다 다른 프레임을 뽑는다
        data = FrameDataset(sample_frames(train, a.frames, epoch), True, STRONG_TF if a.aug == "strong" else None)
        loader = DataLoader(data, a.batch, shuffle=True, drop_last=True, num_workers=a.workers,
                            pin_memory=device.type == "cuda")
        model.train()
        t0, wait, mark, losses = time.time(), 0.0, time.time(), []
        for step, (x, y) in enumerate(loader):
            wait += time.time() - mark  # 데이터를 기다린 시간
            if a.bench and step == 20:  # 준비 구간은 측정에서 뺀다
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
                speed = (step + 1 - 20) * a.batch / sec
                mem = torch.cuda.max_memory_reserved() / 1e9 if device.type == "cuda" else 0
                print(f"{speed:.0f}장/초, 데이터 대기 {wait / sec:.0%}, GPU 메모리 {mem:.1f}GB, "
                      f"에폭당 학습 예상 {steps * a.batch / speed / 60:.1f}분")
                return

        # 서버 /dev/shm(8GB)에 크롭이 올라가 있어, 배치를 키우면 워커 공유 메모리가 부족하다
        prob = predict(model, tune, device, a.batch, a.workers)
        _, label, vprob = to_video(tune["video"], tune["label"], prob)
        s = score(label, vprob)
        history.append({"epoch": epoch, "loss": float(np.mean(losses)), "tune_acc": s["accuracy"],
                        "tune_macro_f1": s["macro_f1"], "sec": time.time() - t0})
        print(json.dumps(history[-1]), flush=True)
        improved = s["macro_f1"] > best
        best, bad = (s["macro_f1"], 0) if improved else (best, bad + 1)
        if improved:
            torch.save(model.state_dict(), out / "best.pt")
            save(s, out / "tune.json")
        # 저장 도중 끊겨도 이전 파일이 남도록 임시 파일에 쓴 뒤 바꾼다
        torch.save({"model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "scaler": scaler.state_dict(), "epoch": epoch, "best": best, "bad": bad,
                    "history": history}, out / "last.tmp")
        (out / "last.tmp").replace(out / "last.pt")
        save(history, out / "history.json")
    save(vars(a), out / "args.json")
    print(f"완료: 조정 세트 최고 Macro F1 {best:.4f}")


if __name__ == "__main__":
    main()
