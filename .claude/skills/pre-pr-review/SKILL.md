---
name: pre-pr-review
description: PR을 만들기 전에 혼자있개 변경을 검사하고 PR 설명 초안을 만든다. 사용자가 PR 준비, 머지 전 점검, PR 설명 작성을 요청할 때 사용한다.
disable-model-invocation: true
---

# PR 전 검사

git add·commit·push와 PR 생성은 하지 않는다. 결과와 초안만 보여 주고 사용자 승인을 기다린다.

## 1. 변경 범위
- `git status`, `git diff --stat main...HEAD`(브랜치가 없으면 작업 트리)로 바뀐 파일을 모은다.
- 영향 받는 영역을 나눈다: frontend / backend / src·scripts / 설정·CI / 문서.

## 2. 검사 (바뀐 영역만, 각 한 번)
- backend·src: 저장소 루트에서 `python -m pytest backend/tests -q`
- frontend: `frontend`에서 `npm run lint`, `npm run typecheck`, `npm run build`
- 실패하면 원인을 적고 고친 부분만 다시 돌린다. 실패를 통과로 적지 않는다.

## 3. 보안·비밀정보
- `git diff`와 새 파일에서 키·토큰·비밀번호 패턴, `.env`, `data/`·`models/`·`outputs/`·`*.db`·`*.pt`·`*.onnx`가 추적 대상에 들어갔는지 `git ls-files`로 확인한다.
- 인증·업로드·관리자 API를 바꿨으면 `/security-review`를 실행한다. 일반 버그 리뷰는 `/code-review`. 인증·데이터 누출·AI Hub 조건 검토가 필요할 때만 `code-reviewer` 에이전트를 호출한다.

## 4. PR 설명 초안
`.github/pull_request_template.md` 형식으로 채운다: 목적, 변경 내용, 테스트(실제 실행한 명령과 결과), 보안 영향, 화면 확인(바꾼 화면만). 실행하지 않은 검사는 "미실행"으로 적는다.
