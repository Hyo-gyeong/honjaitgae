"""모델 A, 모델 B, 대조군."""
import torch
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18

FEATURE_DIM = 512


class FrameNet(nn.Module):
    """모델 A: 이미지 한 장으로 행동을 분류한다. 입력 (B, 3, 224, 224)"""

    def __init__(self, n_classes, pretrained=True, dropout=0.3):
        super().__init__()
        self.backbone = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1 if pretrained else None)
        self.backbone.fc = nn.Identity()  # 512차원 특징을 그대로 꺼내기 위해 분류층을 뗀다
        self.drop = nn.Dropout(dropout)
        self.head = nn.Linear(FEATURE_DIM, n_classes)

    def forward(self, x):
        return self.head(self.drop(self.backbone(x)))

    def freeze(self, n):
        """앞쪽 n단계를 고정한다. 1: 첫 합성곱(stem), 2: stem + layer1. 일반적인 선·질감 특징은 ImageNet 그대로 쓴다."""
        parts = [[self.backbone.conv1, self.backbone.bn1], [self.backbone.layer1]][:n]
        for m in (m for p in parts for m in p):
            for q in m.parameters():
                q.requires_grad = False


class SequenceNet(nn.Module):
    """연속 프레임 특징으로 행동을 분류한다. 입력 (B, T, 512)

    kind="gru":  모델 B. 프레임 순서를 학습한다.
    kind="mean": 대조군. 순서를 버리고 평균만 쓴다. GRU 효과를 분리해 보기 위한 모델이다.
    """

    def __init__(self, n_classes, kind="gru", hidden=256):
        super().__init__()
        self.kind = kind
        if kind == "gru":
            self.gru = nn.GRU(FEATURE_DIM, hidden, batch_first=True)
        else:
            self.proj = nn.Sequential(nn.Linear(FEATURE_DIM, hidden), nn.ReLU())
        self.drop = nn.Dropout(0.3)
        self.head = nn.Linear(hidden, n_classes)

    def forward(self, x):
        if self.kind == "gru":
            _, h = self.gru(x)
            z = h[-1]  # 마지막 시점의 은닉 상태 = 구간 전체의 요약
        else:
            z = self.proj(x).mean(1)
        return self.head(self.drop(z))


class ClipNet(nn.Module):
    """모델 C: 5fps 연속 8장을 한 번에 보는 영상 모델(R(2+1)D-18). 입력 (B, 3, 8, 112, 112)"""

    def __init__(self, n_classes, pretrained=True, dropout=0.5):
        super().__init__()
        from torchvision.models.video import R2Plus1D_18_Weights, r2plus1d_18
        self.backbone = r2plus1d_18(weights=R2Plus1D_18_Weights.KINETICS400_V1 if pretrained else None)
        self.backbone.fc = nn.Identity()
        self.drop = nn.Dropout(dropout)
        self.head = nn.Linear(FEATURE_DIM, n_classes)

    def forward(self, x):
        return self.head(self.drop(self.backbone(x)))


def pick_device():
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")
