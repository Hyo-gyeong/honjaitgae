"""학습된 모델 A로 모든 프레임의 512차원 특징과 확률을 한 번만 계산해 저장한다.

모델 B는 이 파일만으로 학습하므로 GPU가 거의 필요 없다.

사용: python -m src.train.extract_features --splits train tune
"""
import argparse
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

from src.data.dataset import CLASSES, ROOT, FrameDataset, load_frames
from src.models.nets import FrameNet, pick_device


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", nargs="+", default=["train", "tune"])
    ap.add_argument("--weights", default=str(ROOT / "models" / "a" / "best.pt"))
    ap.add_argument("--out", default=str(ROOT / "outputs" / "features"))
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--mem", type=float, default=0.2, help="GPU 메모리 사용 상한 비율")
    ap.add_argument("--limit", type=int, help="클래스당 영상 수 제한(점검용)")
    a = ap.parse_args()

    device = pick_device()
    cuda = device.type == "cuda"
    if cuda:
        torch.cuda.set_per_process_memory_fraction(a.mem)
    model = FrameNet(len(CLASSES), pretrained=False).to(device).eval()
    model.load_state_dict(torch.load(a.weights, map_location=device, weights_only=True))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    for split in a.splits:
        t0 = time.time()
        frames = load_frames(split, limit=a.limit).sort_values(["video", "frame"], ignore_index=True)
        loader = DataLoader(FrameDataset(frames, False), a.batch, num_workers=a.workers, pin_memory=cuda)
        feats, probs = [], []
        with torch.inference_mode(), torch.autocast(device.type, enabled=cuda):
            for x, _ in loader:
                f = model.backbone(x.to(device, non_blocking=True))
                feats.append(f.half().cpu())  # 용량을 줄이려고 float16으로 저장
                probs.append(model.head(f).float().softmax(1).cpu())
        np.savez(out / f"{split}.npz", feat=torch.cat(feats).numpy(), prob=torch.cat(probs).numpy())
        frames.drop(columns="zip").to_csv(out / f"{split}.csv", index=False)
        print(f"{split}: {len(frames)}장, {time.time() - t0:.0f}초", flush=True)


if __name__ == "__main__":
    main()
