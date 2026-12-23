"""모델 B(GRU)와 대조군(평균) 학습. 저장된 특징만 사용한다.

사용: python -m src.train.train_b --kind gru
      python -m src.train.train_b --kind mean
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn

from src.data.dataset import CLASSES, ROOT, class_weights, make_windows
from src.eval.evaluate import save, score, to_video
from src.models.nets import SequenceNet, pick_device


def load(folder, split):
    """특징을 읽고 창을 만든다. 반환: 프레임 표, 특징, 창"""
    frames = pd.read_csv(Path(folder) / f"{split}.csv")
    feat = torch.from_numpy(np.load(Path(folder) / f"{split}.npz")["feat"])
    return frames, feat, make_windows(frames, stride=1 if split == "train" else 4)


def predict(model, feat, windows, device, batch=2048):
    model.eval()
    with torch.inference_mode():
        return torch.cat([model(feat[torch.from_numpy(windows[i:i + batch])].float().to(device)).softmax(1).cpu()
                          for i in range(0, len(windows), batch)]).numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["gru", "mean"], default="gru")
    ap.add_argument("--features", default=str(ROOT / "outputs" / "features"))
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--patience", type=int, default=5)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out")
    a = ap.parse_args()

    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    device = pick_device()
    out = Path(a.out or ROOT / "models" / f"b_{a.kind}")

    frames, feat, windows = load(a.features, "train")
    t_frames, t_feat, t_windows = load(a.features, "tune")
    label = frames["label"].to_numpy()[windows[:, 0]]
    video = frames["video"].to_numpy()[windows[:, 0]]
    t_label = t_frames["label"].to_numpy()[t_windows[:, 0]]
    t_video = t_frames["video"].to_numpy()[t_windows[:, 0]]
    _, first = np.unique(video, return_index=True)
    print(f"학습 영상 {len(first)}, 창 {len(windows)} | 조정 영상 {len(np.unique(t_video))}, 창 {len(t_windows)}",
          flush=True)

    model = SequenceNet(len(CLASSES), a.kind).to(device)
    loss_fn = nn.CrossEntropyLoss(weight=class_weights(label[first]).to(device), label_smoothing=0.1)
    opt = torch.optim.AdamW(model.parameters(), a.lr, weight_decay=0.05)

    best, bad, history = -1.0, 0, []
    for epoch in range(a.epochs):
        model.train()
        t0, losses = time.time(), []
        order = rng.permutation(len(windows))
        for i in range(0, len(order), a.batch):
            idx = order[i:i + a.batch]
            x = feat[torch.from_numpy(windows[idx])].float().to(device)
            loss = loss_fn(model(x), torch.from_numpy(label[idx]).to(device))
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)  # GRU의 기울기 폭주 방지
            opt.step()
            losses.append(loss.item())
        _, vlabel, vprob = to_video(t_video, t_label, predict(model, t_feat, t_windows, device))
        s = score(vlabel, vprob)
        history.append({"epoch": epoch, "loss": float(np.mean(losses)), "tune_acc": s["accuracy"],
                        "tune_macro_f1": s["macro_f1"], "sec": time.time() - t0})
        print(json.dumps(history[-1]), flush=True)
        if s["macro_f1"] > best:
            best, bad = s["macro_f1"], 0
            out.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), out / "best.pt")
            save(s, out / "tune.json")
        else:
            bad += 1
        save(history, out / "history.json")
        if bad >= a.patience:
            break
    print(f"완료: 조정 세트 최고 Macro F1 {best:.4f}")


if __name__ == "__main__":
    main()
