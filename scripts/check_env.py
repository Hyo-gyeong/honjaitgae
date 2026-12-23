"""실행 환경 점검: Python, PyTorch, CUDA, GPU, 디스크.

학습 전에 GPU 서버와 로컬에서 각각 실행해 결과를 기록한다.
사용: python scripts/check_env.py
"""
import platform
import shutil
import subprocess
import sys


def main():
    print("Python:", sys.version.split()[0], "|", platform.platform())
    try:
        import torch
        print("PyTorch:", torch.__version__, "| CUDA 사용 가능:", torch.cuda.is_available())
        if torch.cuda.is_available():
            for i in range(torch.cuda.device_count()):
                p = torch.cuda.get_device_properties(i)
                print(f"  GPU{i}: {p.name}, VRAM {p.total_memory / 1024**3:.1f}GB")
    except ImportError:
        print("PyTorch: 미설치")

    # 공유 GPU는 다른 사용자의 점유 상태도 함께 확인한다
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
             "--format=csv,noheader"], capture_output=True, text=True, check=True)
        print("nvidia-smi:", out.stdout.strip())
    except (FileNotFoundError, subprocess.CalledProcessError):
        print("nvidia-smi: 사용 불가")

    total, used, free = shutil.disk_usage(".")
    print(f"디스크(현재 드라이브): 전체 {total / 1e9:.0f}GB, 여유 {free / 1e9:.0f}GB")


if __name__ == "__main__":
    main()
