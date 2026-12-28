# 혼자있개 화면 (Next.js)

보호자·관리자 화면입니다. 분석은 하지 않고, 브라우저가 분석 서버(`backend/`, FastAPI)를 직접 호출합니다.
그래서 영상이 Vercel을 거치지 않고 Vercel 함수의 요청 크기 제한(4.5MB)에 걸리지 않습니다.

## 로컬 실행
```bash
npm install
cp .env.example .env.local   # 분석 서버 주소
npm run dev                  # http://localhost:3000
```
분석 서버는 저장소 루트에서 `uvicorn backend.app.main:app --port 8000`으로 켭니다.

## Vercel 배포
1. Vercel에서 GitHub 저장소를 가져오고 **Root Directory를 `frontend`** 로 지정합니다. 프레임워크는 Next.js로 자동 인식됩니다.
2. 환경 변수 `NEXT_PUBLIC_API_URL`에 분석 서버 주소를 넣습니다.
3. 분석 서버의 `HONJA_ORIGINS`에 Vercel 주소(예: `https://프로젝트.vercel.app`)를 추가합니다.

분석 서버를 발표용 PC에서 켜 두면, 같은 PC의 브라우저에서 Vercel 주소로 접속해 업로드·분석을 시연할 수 있습니다.
다른 기기에서 접속하려면 분석 서버가 외부에서 접근 가능한 HTTPS 주소를 가져야 합니다.

- `main`에 머지하면 Vercel Production 배포가 자동으로 일어나고, PR 브랜치는 Preview 주소가 만들어집니다. Preview 주소는 매번 달라 `HONJA_ORIGINS`에 없으면 API 호출이 CORS로 막힙니다. 시연은 Production 주소로 합니다.
- `NEXT_PUBLIC_API_URL`은 빌드할 때 코드에 들어갑니다. 값을 바꾸면 다시 배포해야 합니다.
- 소셜 로그인 Callback은 `http://localhost:8000/auth/<제공자>/callback`이므로 발표 PC에서만 동작합니다. 분석 서버의 `HONJA_FRONTEND_URL`을 Vercel 주소로 바꿔야 로그인 후 Vercel 화면으로 돌아옵니다.

### 발표 전 확인 (HTTPS 화면 → localhost 분석 서버)
- Chrome은 공개 사이트(Vercel)가 `localhost`로 요청하면 "로컬 네트워크 접근" 권한을 묻습니다(Chrome 142부터). 발표 PC에서 미리 한 번 접속해 허용해 둡니다. 다른 브라우저는 동작이 다를 수 있어 발표 PC의 Chrome으로 미리 업로드부터 리포트까지 확인합니다.
- 브라우저가 막으면, 같은 PC에서 화면도 로컬로 띄워 시연합니다: `npm run build && npm start` 후 `http://localhost:3000`. 이때는 `HONJA_FRONTEND_URL`을 `http://localhost:3000`으로 되돌립니다.

## 화면
| 경로 | 내용 |
|---|---|
| `/login` | 이메일 로그인·회원가입, 카카오·네이버·구글 로그인 (키가 설정된 제공자만 표시) |
| `/login/callback` | 소셜 로그인 후 토큰을 받아 저장 |
| `/` | 영상 업로드, 촬영한 날, 이탈 구간, 지난 분석 |
| `/videos/[id]` | 분석 진행률, 행동 타임라인, 관심 행동 필터, 판정 수정, 이탈 구간 수정 |
| `/reports` | 하루·주간·월간 리포트와 이전 기간 비교 |
| `/settings` | 캐릭터 견종·이름, 계정(로그아웃·비밀번호 변경), 테마 |
| `/admin` | 수정 보고 집계 (로그인 화면의 관리자 로그인 필요) |
