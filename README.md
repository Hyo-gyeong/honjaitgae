# 혼자있개 — AI 기반 반려견 행동 분석 서비스

보호자가 외출한 동안의 반려견 영상을 AI가 분석해 13종 행동을 기록하고 하루 리포트를 보여주는 미니 프로젝트입니다. 자세한 기획은 [`docs/project_plan.md`](docs/project_plan.md)를 보세요.

- 기간: 2026-12-18 ~ 2026-12-29 (발표)
- 핵심 목표: ResNet18(모델 A)과 ResNet18+GRU(모델 B)를 직접 학습해 정량 비교
- 상태: 기획서, 그룹 분할, 모델 A·B 1·2차 학습, 서비스 화면(Next.js)과 분석 서버(FastAPI) 기본 구성 완료

## 폴더 구조
```
docs/       기획서(project_plan.md, PDF), 도식(diagrams/), 사전 조사
design/     서비스 디자인(service_design.html: 로고·캐릭터, 웹·앱·관리자 화면, 다크 모드)
scripts/    환경·데이터 점검, 도식·PDF 생성 스크립트
src/        data(전처리·Dataset), models, train, eval
backend/    분석 서버(FastAPI): 업로드 분석, 기록·리포트·수정 보고 API
frontend/   웹 화면(Next.js): Vercel 배포, 설명은 frontend/README.md
data/       전처리 결과 (git 제외)
models/     학습된 가중치 (git 제외)
outputs/    평가 결과, 그림 (git 제외)
```

## 실행
```
python scripts/check_env.py
python -I scripts/inspect_dataset.py "<DOG 폴더>"
python -I scripts/inspect_metadata.py "<DOG 폴더>"
python scripts/make_split.py "<원본 폴더>"          # 그룹 분할
python src/data/preprocess.py "<원본 폴더>"         # 224px 크롭
python -m src.train.train_a                         # 모델 A
python -m src.train.extract_features                # 특징 저장
python -m src.train.train_b --kind gru              # 모델 B (대조군은 --kind mean)
uvicorn backend.app.main:app --port 8000          # 분석 서버 (저장소 루트, .venv)
python -m pytest backend/tests -q                 # 분석 서버 테스트
cd frontend && npm install && npm run dev        # 웹 화면 http://localhost:3000
python scripts/make_diagrams.py      # docs/diagrams/*.svg 생성
python scripts/build_plan_pdf.py     # docs/project_plan.pdf 생성 (markdown 패키지, Chrome 필요)
```

## 데이터
- AI Hub "반려동물 구분을 위한 동물 영상"(개 13종 행동). 원본은 저장소에 올리지 않습니다.
- 이용 조건(AI Hub 이용약관·이용정책 기준): 학습용 한정, 상업적 이용 금지, 제3자 제공 금지, 한국지능정보사회진흥원 사업 결과 표기. 자세한 내용은 `docs/technical_design.md`.

## 라이선스
- 소스 코드: [AGPL-3.0](LICENSE). 반려견 검출에 Ultralytics YOLO11n(AGPL-3.0)을 쓰기 때문입니다.
- AI Hub 데이터와 학습된 모델 가중치는 이 라이선스와 별개로 AI Hub 이용 조건을 따르며, 저장소에 포함하지 않습니다.

---

## 학습·실수 기록
작업하며 질문한 내용과 놓치기 쉬운 점을 정리합니다.

### 질문하고 이해한 내용
| 질문 | 정리 |
|---|---|
| 견종마다 행동이 달라서 개체 누출을 걱정하는 건가? | 아니다. 같은 반려견(생김새·배경)이 학습과 평가에 모두 들어가면 모델이 행동 대신 개체를 외워 점수가 부풀 수 있다는 **데이터 누출** 문제다. 견종별 행동 차이와는 별개다. |
| 야외 영상 761건은 학습하기에 충분한가? | 개수 문제가 아니라 **분포** 문제였다. 야외 영상의 64%가 WALKRUN이라 "야외 배경 → 걷기"를 배울 수 있어 학습에서 제외했다. |
| 고양이 데이터를 같이 써도 되나? | 개 데이터만으로 충분한지는 학습 전에는 모른다. 병목은 전체 양이 아니라 소수 클래스(MOUNTING 52건 등)다. 고양이는 쓰지 않기로 했다. |
| "후보"가 무엇인가? | 경쟁 서비스 분석에서 나온 차별화 제안 1~6이다. 이 중 1·2·3만 구현한다. |
| Opus 모델은 언제 쓰나? | 기획서·파일 작업은 Sonnet으로 충분하고, 모델 학습 코드를 짜는 단계에서 다시 판단한다. |
| 무작위 분할과 그룹 분할의 차이는? | 무작위는 영상을 섞어 나누고, 그룹 분할은 같은 개체(대용 키)의 영상을 통째로 한쪽에만 둔다. 무작위 점수가 더 높으면 개체·배경 암기가 점수를 부풀렸다는 신호다. 그룹 분할을 표준 분할로 채택했고 무작위와의 비교 실험은 하지 않는다. |
| 다른 반려견과 비교하는 기능은 가능한가? | 기준이 될 다른 개체의 행동 통계가 없고 AI Hub는 일상 행동 비율을 반영하지 않아 이번에는 불가능하다. 향후 확장으로 둔다. |
| 1차 모델의 accuracy는 왜 낮았나? | 학습 설정 실수로 학습이 덜 됐고, 학습에 없던 견종 한 조합이 조정 세트의 17%를 차지했다. 영상 하나에 라벨이 하나뿐이라 이미지와 라벨이 어긋나거나 두 행동이 겹치는 경우도 있다. 자세한 수치는 `docs/development_log.md`. |
| 백엔드·프론트엔드는 어떤 언어로 만들었나? (Vercel 배포) | 화면은 Next.js(TypeScript)로 만들어 Vercel에 올리고, 분석은 Python FastAPI 서버가 맡는다. Vercel 함수는 요청 4.5MB·실행 300초 제한이 있어 영상 분석을 할 수 없으므로, 브라우저가 영상을 분석 서버로 직접 보낸다. |
| 반려견 검출기는 YOLO가 더 좋은가? | 일반 성능(COCO 기준 정확도·CPU 속도)은 YOLO11n이 torchvision의 가벼운 검출기보다 좋다. 다만 AGPL-3.0이라 웹 서비스로 제공하면 전체 소스 공개 의무가 생긴다. AI Hub 실내 영상 260장으로 직접 재 보니 SSDlite320(IoU≥0.5 83.8%, 116ms)이 YOLO11s(71.2%, 116ms)·YOLO11n(55.4%, 63ms)보다 정확했다. COCO 일반 성능과 실제 데이터 성능은 다를 수 있다. |
| 고양이·곰 인형으로 나와도 반려견으로 인정한다는 말은? | 검출기는 "어디에 무엇이 있는지"를 함께 답한다. 이 서비스는 위치(박스)만 쓰고 종류는 쓰지 않는다. 입력은 반려견 영상뿐이라, 검출기가 소형견을 고양이로 착각해도 박스 위치가 맞으면 그 박스로 잘라 쓴다. 행동 분류는 ResNet18이 따로 한다. |
| 검출기 4종(SSDLite320, YOLO11n 640·320·ONNX 320)을 객관적으로 비교하려면? | 같은 표본 1,300장·같은 PC에서 정확도(P·R·mAP), 속도, CPU·RAM, 10분 연속 실행을 쟀다. YOLO11n은 입력을 640에서 320으로 줄이자 오히려 Recall이 0.606에서 0.813으로 올랐고, ONNX로 바꾸면 정확도는 같고 속도가 1.8배 빨라졌다(28ms→16ms). 결과는 docs/development_log.md. |
| 소셜 로그인에는 무엇이 필요한가? | 카카오·네이버·구글 개발자 사이트에 앱을 등록해 Client ID·Secret을 받고, Redirect URI(`http://localhost:8000/auth/<제공자>/callback`)를 등록한 뒤 `backend/.env`에 넣는다. 네이버는 검수 전, 구글은 테스트 상태에서 등록한 계정만 로그인된다. |

### 놓치기 쉬운 점
- 용량을 라벨 zip 크기 비율로 추정(약 167GB)했는데 실제 Training 원천은 약 23.8GB였다. 비율 추정 대신 파일 크기를 합산해서 확인한다.
- 받는 도중에는 Training 경로가 한 번 더 중첩되어 있었고, 완료 후 `Training\DOG`로 정리되었다. 스크립트에 넘기는 경로를 매번 확인한다.
- Training 원천 이미지는 영상당 13~14장뿐이다(JSON 프레임의 약 13.5%). 프레임 수만 보고 데이터가 충분하다고 판단하지 말고 실제 이미지 수를 센다.
- 파일을 붙여넣어 전달할 때 첨부가 빠지는 경우가 있었다. 전달 후 내용이 보이는지 확인한다.
- 기존 기획안의 수치(45%, 55.8% 등)는 재집계 전까지 참고용이다.
