"""기획서용 다이어그램(SVG)을 생성한다. 모든 흐름은 위에서 아래 한 방향이다.

실행: python scripts/make_diagrams.py  ->  docs/diagrams/*.svg
스타일은 diagram-design 원칙(그림자 없음, 강조색 1~2곳, 낮은 밀도)을 따르고
색은 서비스 디자인의 우드톤 팔레트로 맞춘다.
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent / "docs" / "diagrams"

PAPER, PAPER2 = "#FFFDF8", "#F6EEDF"
INK, MUTED, SOFT, RULE = "#3B2F2A", "#6B5A4E", "#7A6A5E", "#CDBFAE"
ACCENT, ACCENT_TINT = "#B4561E", "#FBE9DA"
LINK, LINK_TINT = "#2F7D6B", "#E3F3EE"
FONT = "'Gowun Dodum','Malgun Gothic','Apple SD Gothic Neo',sans-serif"


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def add(self, s):
        self.parts.append(s)

    def box(self, x, y, w, h, title, sub="", kind="base"):
        fill, stroke, sw = {
            "base": (PAPER, INK, 1.2),
            "focal": (ACCENT_TINT, ACCENT, 1.8),
            "user": (LINK_TINT, LINK, 1.4),
            "soft": (PAPER2, RULE, 1),
        }[kind]
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        cx = x + w / 2
        if sub:
            n = len(sub.split("\n"))
            ty = y + h / 2 - 5 - (n - 1) * 8
            self.add(f'<text x="{cx}" y="{ty}" text-anchor="middle" font-size="14.5" font-weight="700" fill="{INK}">{escape(title)}</text>')
            for i, line in enumerate(sub.split("\n")):
                self.add(f'<text x="{cx}" y="{ty + 19 + i*15}" text-anchor="middle" font-size="12" fill="{SOFT}">{escape(line)}</text>')
        else:
            self.add(f'<text x="{cx}" y="{y + h/2 + 5}" text-anchor="middle" font-size="14.5" font-weight="700" fill="{INK}">{escape(title)}</text>')

    def arrow(self, pts, label="", color=MUTED, dash=False):
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        da = ' stroke-dasharray="5 4"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.4"{da} marker-end="url(#ah)"/>')
        if label:
            x, y = pts[0][0], (pts[0][1] + pts[1][1]) / 2
            self.add(f'<text x="{x + 8}" y="{y + 4}" font-size="11.5" fill="{SOFT}">{escape(label)}</text>')

    def text(self, x, y, s, size=12, fill=SOFT, anchor="start", weight=400):
        self.add(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{fill}">{escape(s)}</text>')

    def save(self, name):
        head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
            f'font-family="{FONT}">'
            f'<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,1 L9,5 L0,9 z" fill="{MUTED}"/></marker></defs>'
            f'<rect width="{self.w}" height="{self.h}" fill="{PAPER}"/>'
        )
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text(head + "".join(self.parts) + "</svg>", encoding="utf-8")


def down(s, x, y1, y2, **kw):
    s.arrow([(x, y1), (x, y2)], **kw)


def system():
    """서비스 시스템 구성: 브라우저(Vercel 화면)에서 분석 서버를 거쳐 다시 화면에 표시."""
    s = Svg(720, 700)
    X, W, H = 170, 380, 58
    cx = X + W / 2
    rows = [
        (18, "웹 화면 · Next.js (Vercel 배포)", "보호자: MP4 업로드 · 이탈 구간 표시 · 판정 수정", "user"),
        (118, "분석 서버 · FastAPI (발표용 PC, ngrok 고정 주소)", "로그인 · 업로드 · 판정 수정 · 리포트 · 관리자 API", "base"),
        (212, "영상 처리 · OpenCV", "5fps 샘플링 · YOLO11n(ONNX) 반려견 검출\n연속 8장에 같은 영역을 적용해 크롭", "base"),
        (306, "행동 분류 AI · PyTorch", "R(2+1)D-18 (모델 C, 연속 8장)\n13종 확률 · 판단 보류 · 판정 불가", "focal"),
        (400, "SQLite", "2초 단위 행동 기록 · 이탈 구간 · 수정 보고\n영상은 분석 후 삭제", "base"),
    ]
    for y, t, sub, k in rows:
        s.box(X, y, W, H, t, sub, k)
    down(s, cx, 76, 118, label="영상은 브라우저에서 ngrok 주소로 분석 서버에 직접 전송")
    for y in (176, 270, 364):
        down(s, cx, y, y + 36)
    cols = [(20, "하루·주간·월간 리포트", "평균 · 날짜 비교 · 특이점 요약"), (255, "행동별 보호자 가이드", "의미 · 확인 사항 · 출처"),
            (490, "수정 보고 집계", "모델 오류 · 입력 오류 후보")]
    for x, t, sub in cols:
        s.box(x, 508, 210, H, t, sub)
        s.arrow([(cx, 458), (cx, 482), (x + 105, 482), (x + 105, 508)] if x != 255 else [(cx, 458), (cx, 508)])
    s.box(20, 618, 680, 56, "웹 화면에 표시", "보호자: 타임라인 · 관심 행동 필터 · 리포트  |  관리자: 오류 후보 검토", "user")
    for x, *_ in cols:
        down(s, x + 105, 566, 618)
    s.save("system.svg")


def training():
    """학습·평가 파이프라인."""
    s = Svg(720, 820)
    X, W, H = 190, 340, 58
    cx = X + W / 2
    items = [
        (18, "AI Hub 개 영상 데이터", "Training 39,537건 · Validation 4,949건", "base"),
        (110, "이미지·라벨 매핑 검증", "영상 ID · 프레임 번호 · 클래스 코드 연결", "base"),
        (202, "실내 영상 선택 · 그룹 분할", "학습 80% · 조정 20% (Training), 평가 (Validation)", "base"),
        (294, "바운딩박스 크롭 · 증강", "배경 영향 감소 · 클래스 불균형 대응", "base"),
    ]
    for y, t, sub, k in items:
        s.box(X, y, W, H, t, sub, k)
    for y in (76, 168, 260):
        down(s, cx, y, y + 34)
    s.box(60, 410, 270, 66, "모델 A (Baseline)", "ResNet18 단일 프레임\n이미지 학습 · 영상 단위 평가", "base")
    s.box(390, 410, 270, 66, "모델 B (개선)", "ResNet18 특징 + GRU\n프레임 순서 학습", "focal")
    s.arrow([(cx, 352), (cx, 382), (195, 382), (195, 410)])
    s.arrow([(cx, 352), (cx, 382), (525, 382), (525, 410)])
    s.box(X, 536, W, H, "성능 평가", "Accuracy · Macro F1 · Confusion Matrix · 지연시간", "base")
    s.arrow([(195, 476), (195, 506), (cx, 506), (cx, 536)])
    s.arrow([(525, 476), (525, 506), (cx, 506), (cx, 536)])
    s.box(X, 640, W, H, "오류 분석 → 개선 실험", "문제 → 가설 → 실험 → 결과 → 해석", "base")
    down(s, cx, 594, 640)
    down(s, cx, 698, 734)
    s.box(X, 734, W, 54, "최종 가중치", "서비스 추론에 사용", "user")
    s.save("training.svg")


def models():
    """모델 A·B·C의 구조 비교. 서비스 최종 모델은 C."""
    s = Svg(720, 490)
    W = 220
    for x0, title, steps, kind in (
        (15, "모델 A · ResNet18", ["프레임 1장", "ResNet18 (전이학습)", "분류기 FC", "행동 13종 확률"], "base"),
        (250, "모델 B · ResNet18 + GRU", ["프레임 N장 (5fps 연속)", "ResNet18 특징 추출", "GRU (시간 흐름)", "행동 13종 확률"], "base"),
        (485, "모델 C · R(2+1)D-18 (최종)", ["연속 8장 (5fps, 약 1.6초)", "8장 통합 크롭 112px", "R(2+1)D-18 (시공간)", "행동 13종 확률"], "focal"),
    ):
        s.text(x0 + W / 2, 30, title, 14, INK, "middle", 700)
        for i, t in enumerate(steps):
            y = 56 + i * 96
            k = "focal" if (kind == "focal" and i == 2) else ("user" if i in (0, 3) else "base")
            s.box(x0, y, W, 50, t, "", k)
            if i < 3:
                down(s, x0 + W / 2, y + 50, y + 96)
    s.text(360, 456, "세 모델은 같은 학습 분할로 학습하고 같은 조정 영상으로 비교합니다.", 12, SOFT, "middle")
    s.text(360, 476, "서비스는 모델 C를 씁니다.", 12, SOFT, "middle")
    s.save("models.svg")


def scenario():
    """보호자 시나리오."""
    s = Svg(720, 800)
    X, W, H = 150, 320, 52
    cx = X + W / 2
    steps = [
        (18, "영상 업로드", "퇴근 후 촬영 영상을 올림", "user"),
        (104, "이탈 구간 표시", "산책 · 여행 · 병원 · 맡김 → 분석 제외", "user"),
        (190, "AI 분석", "반려견 검출 · 구간별 행동 분류", "base"),
        (276, "하루 요약 · 타임라인 확인", "관심 행동 필터 · 주간 비교", "base"),
    ]
    for y, t, sub, k in steps:
        s.box(X, y, W, H, t, sub, k)
        if y < 276:
            down(s, cx, y + H, y + 86)
    # 분기: 판정 확인
    dy = 380
    s.add(f'<polygon points="{cx},{dy} {cx+110},{dy+44} {cx},{dy+88} {cx-110},{dy+44}" fill="{PAPER}" stroke="{INK}" stroke-width="1.2"/>')
    s.text(cx, dy + 49, "AI 판정이 맞는가?", 14, INK, "middle", 700)
    down(s, cx, 328, dy)
    s.box(540, dy + 14, 160, 60, "판정 수정", "관리자에게 보고", "focal")
    s.arrow([(cx + 110, dy + 44), (540, dy + 44)], label="")
    s.text(cx + 118, dy + 36, "아니오", 11.5, SOFT)
    down(s, cx, dy + 88, dy + 140, label="예")
    s.arrow([(620, dy + 74), (620, dy + 176), (cx + 160, dy + 176)])
    s.box(X, dy + 140, W, H + 4, "행동별 보호자 가이드 확인", "의미 · 확인 사항 · 상담이 필요할 수 있는 상황 · 출처", "base")
    down(s, cx, dy + 196, dy + 240)
    s.box(X, dy + 240, W, H, "필요 시 수의사 · 훈련사 상담", "서비스는 진단하지 않음", "user")
    s.save("scenario.svg")


def classes():
    """실내 Training 영상의 클래스별 건수."""
    data = [("엎드리기 BODYLOWER", 6119), ("앉기 SIT", 5973), ("앞발 하나 들기 FOOTUP", 4017), ("걷기·뛰기 WALKRUN", 3485),
            ("꼬리 흔들기 TAILING", 2593), ("두 앞발 들기 FEETUP", 2571), ("눕기 LYING", 2387), ("돌기 TURN", 1677),
            ("머리 들이밀기 HEADING", 1318), ("몸 긁기 BODYSCRATCH", 1170), ("몸 털기 BODYSHAKE", 1050),
            ("꼬리 내림 TAILLOW", 426), ("마운팅 MOUNTING", 415)]
    row, left, maxw = 30, 210, 400
    s = Svg(720, 40 + row * len(data) + 40)
    s.text(left, 24, "실내 Training 영상 수 (총 33,201건)", 13, INK, "start", 700)
    for i, (name, n) in enumerate(data):
        y = 40 + i * row
        w = n / 6119 * maxw
        s.text(left - 10, y + 17, name, 12.5, INK, "end")
        s.add(f'<rect x="{left}" y="{y+3}" width="{w:.1f}" height="20" rx="4" fill="{ACCENT if i in (0, len(data)-1) else RULE}"/>')
        s.text(left + w + 8, y + 18, f"{n:,}", 12, SOFT)
    s.save("classes.svg")


def schedule():
    """12/22~12/29 일정: 세로 타임라인."""
    days = [("12/22", "기획서 · 프로젝트 구조 · 데이터 점검"), ("12/23", "라벨 매핑 · 그룹 분할 · YOLO · 모델 A 학습"),
            ("12/24", "모델 A 평가 · 오류 분석"), ("12/25", "모델 B 학습 · 가이드 조사"),
            ("12/26", "A·B 비교 · 개선 실험 · 가이드 JSON"), ("12/27", "웹 화면 연결 · 이탈 구간 · 수정 · 필터 · 가이드"),
            ("12/28", "수정 보고 · 관리자 · 주간·월간 리포트 · 발표 자료"), ("12/29", "리허설 · 발표")]
    s = Svg(720, 40 + 52 * len(days))
    s.add(f'<line x1="120" y1="34" x2="120" y2="{22 + 52 * len(days)}" stroke="{RULE}" stroke-width="2"/>')
    for i, (d, t) in enumerate(days):
        y = 40 + i * 52
        focal = i in (1, 3)
        s.add(f'<circle cx="120" cy="{y}" r="7" fill="{ACCENT if focal else PAPER}" stroke="{ACCENT if focal else INK}" stroke-width="1.6"/>')
        s.text(100, y + 5, d, 14, INK, "end", 700)
        s.text(142, y + 5, t, 13.5, INK)
    s.save("schedule.svg")


if __name__ == "__main__":
    system(); training(); models(); scenario(); classes(); schedule()
    print("ok", sorted(p.name for p in OUT.glob("*.svg")))
