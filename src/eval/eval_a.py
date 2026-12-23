"""모델 A의 학습·조정 성능을 같은 조건으로 채점해 과적합 정도를 비교한다.

조건: 영상마다 6장(시드 0, 앞 프레임 포함 전체에서 추출), 변환 없음, 영상 단위 확률 평균.
사용: python -m src.eval.eval_a --weights models/a_e5/best.pt --out outputs/eval_a/a_e5
"""
import argparse
from pathlib import Path

import torch

from src.data.dataset import CLASSES, load_frames, sample_frames
from src.eval.evaluate import save, score, to_video
from src.models.nets import FrameNet, pick_device
from src.train.train_a import predict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", nargs="+", default=["train", "tune"])
    ap.add_argument("--frames", type=int, default=6)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--mem", type=float, default=0.2, help="GPU 메모리 사용 상한 비율")
    ap.add_argument("--limit", type=int, help="클래스당 영상 수 제한(점검용)")
    a = ap.parse_args()

    device = pick_device()
    if device.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(a.mem)
    model = FrameNet(len(CLASSES), pretrained=False).to(device)
    model.load_state_dict(torch.load(a.weights, map_location=device, weights_only=True))
    for split in a.splits:
        frames = sample_frames(load_frames(split, limit=a.limit), a.frames, 0)
        prob = predict(model, frames, device, a.batch, a.workers)
        _, label, vprob = to_video(frames["video"], frames["label"], prob)
        s = score(label, vprob)
        save(s, Path(a.out) / f"{split}.json")
        print(f"{split}: Accuracy {s['accuracy']:.4f}, Macro F1 {s['macro_f1']:.4f}", flush=True)


if __name__ == "__main__":
    main()
