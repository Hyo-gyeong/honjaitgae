# src — 모델 학습·평가 지침

공통 규칙은 루트 `CLAUDE.md`를 따른다. 이 파일은 `src/` 작업에만 적용한다.

## 고정된 실험 조건 (바꾸려면 사전 승인)
- 모델 A: ImageNet 사전학습 ResNet18 단일 프레임. 모델 B: 모델 A 특징(512차원) + GRU, 대조군은 같은 특징의 평균. 서비스 기본은 `models/a_reg/best.pt`.
- 분할: Training만 (견종, 성별, 나이, 중성화) 그룹 분할(`data/splits/`). 분할 파일과 전처리 결과(`data/crops/`)를 다시 만들거나 고치지 않는다.
- 채점: 같은 조정 세트에서 영상 단위 Accuracy·Macro F1·클래스별 Recall·Confusion Matrix(`src/eval/evaluate.py`).
- Validation은 모델·임계값을 확정한 뒤 최종 평가에 한 번만 쓴다. 학습·조기 종료·튜닝·임계값 결정에 쓰지 않는다.

## 데이터·가중치 보호
- AI Hub 원본은 zip에서 직접 읽는다. 원본을 풀거나 수정·삭제하지 않고, 외부에 공유하지 않는다(학습용 한정·제3자 제공 금지).
- `data/`, `models/`, `outputs/`의 기존 파일은 지우거나 덮어쓰지 않는다. 새 실험은 새 폴더(`models/<실험명>/`)에 저장한다.

## 기록
- 실험마다 설정(`args.json`), 학습 기록(`history.json`), 조정 세트 지표를 저장한다. seed는 42로 고정되어 있다(`train_a.py` 코드 고정, `train_b.py`는 `--seed`). 바꾸면 기록에 남긴다.
- 결과·오류 분석·사용한 GPU 시간은 `docs/development_log.md`에 쓴다. 실제로 잰 수치만 쓴다.

## GPU
- GPU 학습 실행은 매번 사전 승인을 받는다. 서버 접속과 파일 전송(SSH·SCP)은 승인 없이 한다. 로컬 CPU로 소량 데이터 점검을 먼저 통과시킨다.
