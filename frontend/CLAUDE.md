# frontend — Next.js 화면 지침

공통 규칙은 루트 `CLAUDE.md`를 따른다. 이 파일은 `frontend/` 작업에만 적용한다.

## 기술
- Next.js 16(App Router) · React 19 · TypeScript. Next 16은 API가 바뀌었으므로 쓰기 전에 `node_modules/next/dist/docs/`를 확인한다.
- 디자인은 `design/service_design.html`이 기준이다(우드톤 라이트·다크, Jua·Gowun Dodum, 시바견 로고, 이모지 금지). 새 화면도 `src/app/globals.css`의 기존 클래스와 `src/components/`를 재사용한다.

## 규칙
- 모든 화면은 휴대폰 폭(약 360px)부터 PC까지 깨지지 않아야 한다. 가로 넘침을 만들지 않는다.
- API 호출은 `src/lib/api.ts`의 `api()`만 쓴다(Bearer 토큰 첨부, 401 처리). 화면마다 fetch를 새로 만들지 않는다.
- 로그인이 필요한 화면은 `RequireLogin`으로 감싼다. 관리자 화면은 로그인 화면의 관리자 로그인(아이디 `HONJA_ADMIN_USER`, 비밀번호 `HONJA_ADMIN_PASSWORD`)으로 받은 토큰을 sessionStorage에 두고 쓴다. 관리자 메뉴는 관리자로 로그인한 탭에서만 보인다.
- 데이터를 불러오는 화면은 로딩·오류·빈 상태를 모두 보여 준다. 오류 문구는 무엇이 잘못됐고 어떻게 하면 되는지 쓴다.
- 브라우저에 노출되는 값은 `NEXT_PUBLIC_*`뿐이다. 비밀키·관리자 비밀번호·OAuth Client Secret을 화면 코드나 `NEXT_PUBLIC_*`에 넣지 않는다.
- Vercel에서는 빌드 시점에 `NEXT_PUBLIC_API_URL`이 코드에 박힌다. 값을 바꾸면 다시 배포해야 한다.

## 완료 기준 (frontend 폴더에서)
- `npm run lint`, `npm run typecheck`, `npm run build`가 모두 통과한다.
- 화면을 바꿨으면 라이트·다크와 모바일 폭을 직접 확인한다.
