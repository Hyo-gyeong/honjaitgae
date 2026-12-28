# backend — FastAPI 분석 서버 지침

공통 규칙은 루트 `CLAUDE.md`를 따른다. 이 파일은 `backend/` 작업에만 적용한다.

## 구조
- `app/main.py` API, `app/auth.py` 로그인(자체·카카오·네이버·구글 OAuth), `app/db.py` SQLite, `app/inference.py` 5fps 추론(기본 통합 크롭 R(2+1)D-18, `HONJA_MODEL=areg`이면 a_reg), `app/detector.py` 반려견 검출(YOLO11n ONNX, dog만·0.10), `app/reports.py` 리포트·관리자 집계, `app/config.py` 환경 변수.
- 발표 환경: 발표 PC의 `localhost:8000`, DB는 `backend/data/honja.db`(SQLite). 외부 호스팅으로 옮기지 않는다.

## 보안 규칙
- 사용자 데이터 API는 `Depends(user_key)`로 로그인 사용자를 받고, 영상은 `need_video()`로 소유자를 확인한다. 다른 사용자의 데이터가 보이는 경로를 만들지 않는다.
- OAuth는 일회용 `state` 확인과 `config.API_URL` 기반 고정 Redirect URI를 유지한다. 세션 토큰은 해시만 DB에 저장한다.
- 관리자 API는 `POST /admin/login`(아이디 `HONJA_ADMIN_USER`, 비밀번호 `HONJA_ADMIN_PASSWORD`)으로 받은 `X-Admin-Token`으로만 연다. 세션은 서버 메모리에 해시로 두고 12시간 뒤 만료된다. 비밀번호가 비어 있으면 막힌 상태가 정상이다.
- 업로드는 크기 제한(`MAX_UPLOAD_MB`)을 지키고, 분석이 끝나면 성공·실패와 관계없이 영상 파일을 지운다.
- 토큰·비밀번호·Client Secret·인가 코드를 로그·오류 메시지·응답에 넣지 않는다. 비밀값은 `backend/.env`에만 둔다.
- 새 환경 변수는 `backend/.env.example`에 이름과 설명만 추가한다.

## 완료 기준 (저장소 루트에서)
- `python -m pytest backend/tests -q` 통과. 테스트는 무작위 가중치·합성 영상·`HONJA_DETECTOR=full`을 쓰며 실제 `.env` 키를 읽지 않는다.
- API를 바꾸면 `frontend/src/lib/api.ts`의 타입과 호출부도 함께 맞춘다.
