# CLAUDE.md — 혼자있개

반려견 영상을 분석해 13종 행동을 분류하고, 하루 리포트를 보여주는 서비스. 기획은 `docs/project_plan.md`.

## 실행법
- 환경 점검: `python scripts/check_env.py`
- 데이터 구조 검증: `python -I scripts/inspect_dataset.py "<DOG 폴더>"`
- 메타데이터 집계: `python -I scripts/inspect_metadata.py "<DOG 폴더>"`
- 그룹 분할: `python scripts/make_split.py "<원본 폴더>"`
- 크롭 전처리: `python src/data/preprocess.py "<원본 폴더>"` (중단되면 같은 명령으로 재개)
- 학습(`.venv` 사용, 저장소 루트에서): `python -m src.train.train_a` → `python -m src.train.extract_features` → `python -m src.train.train_b --kind gru|mean`
- 분석 서버: `uvicorn backend.app.main:app --port 8000` (저장소 루트, `.venv`), 테스트 `python -m pytest backend/tests -q`
- 화면: `cd frontend && npm run dev`, 검사 `npm run lint` · `npm run typecheck` · `npm run build` (Next.js, 주소는 `NEXT_PUBLIC_API_URL`), 배포는 Vercel(Root Directory `frontend`)
- 의존성: `pip install -r requirements.txt`, torch는 CUDA 버전에 맞춰 별도 설치

## 작업 위임·승인 (전역 지침의 "실행 전 허락" 규칙을 이 프로젝트에서 구체화)
- 사용자가 승인한 작업 범위 안의 코드 수정·테스트·린트·빌드는 매 단계 다시 묻지 않고 진행한다. 범위를 벗어나는 변경이 필요하면 멈추고 묻는다.
- 아래는 범위 안이라도 매번 따로 승인받는다: git add·commit·push·merge·reset·init·원격 연결, SSH·SCP·GPU 서버 작업, 외부 서비스 연결·배포(Vercel 등), `data/`·`models/`·`outputs/` 변경·삭제, 의존성 추가·삭제(`npm ci`, `pip install -r` 재설치는 제외), 유료 서비스.
- `.claude/settings.json`의 권한 규칙과 Hook이 위 항목 일부를 막거나 확인을 요청한다. 문자열 검사라서 완전하지 않으므로 규칙 자체를 지킨다.

## 폴더별 지침·도구
- `frontend/CLAUDE.md`, `backend/CLAUDE.md`, `src/CLAUDE.md`에 폴더별 규칙과 완료 기준이 있다.
- 계획 검증 `/grill-me`, UI 설계 `/frontend-design`(화면을 만들거나 바꿀 때만), 변경 리뷰 `/code-review`, 보안 `/security-review`, 배포 전 `engineering:deploy-checklist`.
- 프로젝트 전용: `/model-evaluation`(실험 비교·기록), `/pre-pr-review`(PR 전 검사와 PR 설명 초안), 읽기 전용 리뷰 에이전트 `code-reviewer`(인증·데이터 누출·AI Hub 조건 검토가 필요할 때만).

## 브랜치·커밋 규칙
- `main`은 항상 동작하는 상태만 유지. 직접 푸시 금지.
- 기능은 `feat/기능명`, 버그는 `fix/버그명` 브랜치에서 작업 후 Pull Request로 머지. CI(`.github/workflows/ci.yml`)가 통과하면 `auto-merge.yml`이 Squash로 자동 머지한다(소유자 PR, Dependabot 패치·마이너). Dependabot 메이저 업데이트는 검토 후 직접 머지한다. Force Push 금지.
- `main`에 머지하면 Vercel Production 배포가 자동으로 일어날 수 있다.
- 커밋은 기능별·파일별로 나눈다. 메시지는 영어, Conventional Commits(`feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`).
- 커밋 메시지에 AI 도구 관련 문구(Co-Authored-By 등)를 쓰지 않는다.
- **사용자 허락 없이 `git add`, `git commit`, `git push`를 실행하지 않는다.**

## 건드리면 안 되는 것
- `data/`, `models/`, `outputs/` 안의 파일은 저장소에 올리지 않는다 (`.gitignore`).
- AI Hub 원본 zip(`Downloads` 폴더)은 수정·삭제하지 않는다. 압축 해제는 허락을 받고 한다.
- `.env`, `*.key`, GPU 서버 주소·계정은 파일에 쓰지 않는다.
- Validation 데이터는 최종 평가용이다. 학습·튜닝에 쓰지 않는다. (Training 확보 후 기준)

## 라이브러리
- 사용: PyTorch, torchvision, OpenCV, NumPy, Pandas, scikit-learn, FastAPI, SQLite, Next.js(TypeScript)
- 사용 안 함: Streamlit(Vercel 배포 불가)
- 반려견 검출: YOLO11n ONNX 320(onnxruntime, AGPL-3.0). 선정 근거는 `docs/development_log.md`의 검출기 벤치마크
- Next.js 16은 API가 바뀌었으므로 코드 작성 전 `frontend/node_modules/next/dist/docs/`를 확인한다.

## 핵심 설계 원칙
1. 감정·스트레스·통증·질병을 진단하지 않는다. 알림은 "확인해 보세요" 수준의 관찰 정보로 쓴다.
2. 측정하지 않은 성능 수치를 문서·발표에 쓰지 않는다. 실행한 결과만 기록한다.
3. 학습·조정 분할은 (견종, 성별, 나이, 중성화) 조합 단위 **그룹 분할**로 한다. 채점은 영상 단위로 한다.
4. 행동 라벨은 JSON의 한글 문자열이 아니라 **zip 파일명(클래스 코드)** 으로 정한다.
5. 개 데이터의 **실내 영상만** 학습한다. 야외 영상과 고양이 데이터는 쓰지 않는다.
6. 추론 입력은 학습 데이터와 같은 **5fps**로 샘플링한다.
7. 모델 A(ResNet18)와 모델 B(ResNet18+GRU)는 같은 분할·평가 조건에서 비교한다.
8. 시뮬레이션 데이터(예: 가상 7일 기록)는 실제 관찰 데이터와 반드시 구분해 표시한다.
9. 구현 범위는 `docs/project_plan.md` 3.4를 따른다. 모델 학습·평가를 우선한다.
10. 공유 GPU는 실행 직전 점유 상태를 확인하고, 로컬에서 검증한 코드만 한 번에 하나씩 돌린다.

## 기록
- 사용자가 질문하거나 이해하지 못한 내용, 사용자가 한 실수는 `docs/development_log.md`의 "질문과 주의점 정리" 절에 남긴다. 전역 지침의 README 기록 규칙을 이 프로젝트에서 대신한다. `README.md`는 방문자용 소개 문서로 유지한다.

## 반복 오류·규칙
- (같은 실수를 두 번 지적받으면 여기에 추가한다)
