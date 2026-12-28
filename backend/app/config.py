"""백엔드 설정. 모두 환경 변수로 바꿀 수 있다."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# backend/.env의 KEY=VALUE를 읽는다. 이미 설정된 환경 변수가 우선한다. (.env는 git에 올리지 않는다)
_env = ROOT / "backend" / ".env"
if _env.exists():
    for line in _env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

DATA = Path(os.getenv("HONJA_DATA", ROOT / "backend" / "data"))

WEIGHTS = Path(os.getenv("HONJA_WEIGHTS", ROOT / "models" / "a_reg" / "best.pt"))
# 행동 모델. clip(기본): 통합 크롭 R(2+1)D-18(8장 클립, 4장 간격 + 구간 마지막 8장). areg: 프레임별 ResNet18
MODEL = os.getenv("HONJA_MODEL", "clip")
CLIP_WEIGHTS = Path(os.getenv("HONJA_CLIP_WEIGHTS", ROOT / "models" / "c_unified" / "final.pt"))
DETECTOR = os.getenv("HONJA_DETECTOR", "yolo")  # full이면 검출 없이 화면 전체를 쓴다(테스트용)
DETECTOR_WEIGHTS = Path(os.getenv("HONJA_DETECTOR_WEIGHTS", ROOT / "models" / "detectors" / "yolo11n.onnx"))
DB_PATH = DATA / "honja.db"
UPLOAD_DIR = DATA / "uploads"  # 분석이 끝나면 영상은 지운다

# 화면(Next.js) 주소. Vercel 주소는 쉼표로 이어 붙인다.
ORIGINS = [o.strip() for o in os.getenv("HONJA_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
ADMIN_USER = os.getenv("HONJA_ADMIN_USER", "admin")  # 관리자 로그인 아이디
ADMIN_PASSWORD = os.getenv("HONJA_ADMIN_PASSWORD", "")  # 관리자 화면 비밀번호. 비어 있으면 관리자 API를 막는다

# 로그인
SESSION_DAYS = 30
API_URL = os.getenv("HONJA_API_URL") or "http://localhost:8000"  # 소셜 로그인 Redirect URI의 앞부분
# .env에 빈 값으로 적어 둔 경우에도 기본값을 쓴다
FRONTEND_URL = os.getenv("HONJA_FRONTEND_URL") or (ORIGINS[0] if ORIGINS else "http://localhost:3000")
# 소셜 로그인 키. ID가 비어 있는 제공자는 화면에 버튼이 나오지 않는다.
OAUTH = {p: {"id": os.getenv(f"{p.upper()}_CLIENT_ID", ""), "secret": os.getenv(f"{p.upper()}_CLIENT_SECRET", "")}
         for p in ("kakao", "naver", "google")}

FPS = 5                  # 학습 데이터와 같은 간격으로 프레임을 뽑는다
WINDOW_SEC = 2           # 타임라인 한 칸의 길이
# 판단 보류 기준. 조정 세트로 임계값을 정하기 전까지 쓰는 임시값이다.
HOLD_THRESHOLD = float(os.getenv("HONJA_HOLD", "0.4"))
HIGH_PROB = 0.7          # 이 확률 이상인데 수정되면 모델 오류 후보로 본다
SIM_PREFIX = "[시뮬레이션]"  # 발표용 가상 기록의 영상 이름 머리말. 리포트에 안내 문구를 띄운다
MAX_UPLOAD_MB = int(os.getenv("HONJA_MAX_MB", "500"))
