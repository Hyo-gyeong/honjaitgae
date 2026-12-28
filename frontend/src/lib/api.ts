// 분석 서버(FastAPI) 호출. 브라우저가 서버를 직접 부르므로 영상이 Vercel을 거치지 않는다.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Behavior = { code: string; name: string; group: "rest" | "active" };
export type Away = { start: number; end: number; reason: Reason };
export type Reason = "walk" | "travel" | "hospital" | "care" | "other";
export type Win = {
  idx: number; start: number; end: number; label: number | null; prob: number | null;
  top3: [number, number][]; hold: boolean; kind: "analyze" | "away" | "missing"; user_label: number | null;
};
export type BehaviorStat = { code: string; sec: number; count: number; share: number | null; per_hour: number | null; change?: number | null };
export type Summary = {
  analyzed_sec: number; away_sec: number; missing_sec: number; hold_sec: number;
  rest_ratio: number | null; behaviors: BehaviorStat[];
};
export type VideoItem = { id: string; filename: string; recorded_on: string; created_at: string; status: "processing" | "done" | "failed"; progress: number; duration: number | null };
export type Video = VideoItem & { error: string | null; away: Away[]; windows: Win[]; summary?: Summary };
export type Compare = Record<"current" | "previous", Summary & { from: string; to: string; simulated: boolean }>;

// 여러 날을 합친 요약(평균·비교). 1시간당 횟수는 기간의 횟수 합 ÷ 분석 시간 합이다
export type Pooled = Summary & { days: number; active_ratio: number | null };
export type DayPoint = Pooled & { date: string };
export type Average = { end: string; series: DayPoint[]; day30: Pooled; months: (Pooled & { month: string })[]; year: Pooled; simulated: boolean };
export type Insight = { rule: "spike" | "drop" | "streak" | "activity"; code: string | null; text: string };
export type DayCompare = { date: string; day: Pooled; day30: Pooled; month: Pooled; year: Pooled; insights: Insight[]; simulated: boolean };

export const REASONS: Record<Reason, string> = { walk: "산책", travel: "여행", hospital: "병원", care: "다른 곳에 맡김", other: "기타" };

export type Me = { id: number; provider: "local" | "kakao" | "naver" | "google"; email: string | null };

// 로그인 토큰. 분석 서버가 발급하고, 요청마다 Authorization 헤더로 보낸다.
const TOKEN = "honja-token";
export const getToken = () => localStorage.getItem(TOKEN);
export const setToken = (t: string) => localStorage.setItem(TOKEN, t);
export const clearToken = () => localStorage.removeItem(TOKEN);

// 관리자 로그인 토큰. 탭을 닫으면 사라지도록 sessionStorage에 둔다. 바뀌면 메뉴가 다시 그려지게 알린다.
const ADMIN = "honja-admin-token";
export const ADMIN_EVENT = "honja-admin";
export const getAdminToken = () => sessionStorage.getItem(ADMIN);
export const setAdminToken = (t: string) => { sessionStorage.setItem(ADMIN, t); dispatchEvent(new Event(ADMIN_EVENT)); };
export const clearAdminToken = () => { sessionStorage.removeItem(ADMIN); dispatchEvent(new Event(ADMIN_EVENT)); };

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const admin = path.startsWith("/admin/");
  const token = admin ? null : getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const adminToken = admin ? getAdminToken() : null;
  if (adminToken) headers.set("X-Admin-Token", adminToken);
  headers.set("ngrok-skip-browser-warning", "1");  // 서버를 ngrok 무료 주소로 열었을 때 안내 화면 대신 API 응답을 받는다
  let res: Response;
  try {
    res = await fetch(API_URL + path, { ...init, headers });
  } catch {
    throw new Error(`분석 서버(${API_URL})에 연결할 수 없습니다. 서버를 켠 뒤 다시 시도하세요.`);
  }
  if (res.status === 401 && admin) {
    clearAdminToken(); // 관리자 세션이 만료됐거나 서버를 다시 켰다. 로그인 실패는 화면에서 문구로 보여 준다
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    if (path !== "/admin/login") location.assign("/login?admin=1");
  } else if (res.status === 401 && !path.startsWith("/auth/")) {
    clearToken(); // 만료되었거나 로그아웃된 토큰
    // 컴포넌트 밖이라 router를 쓸 수 없고, 화면 상태도 비워야 하므로 페이지를 새로 연다
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    location.assign("/login");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `요청을 처리하지 못했습니다 (${res.status}).`);
  }
  if (res.status === 204) return undefined as T;  // 삭제처럼 돌려줄 내용이 없는 응답
  return res.json();
}

export function clock(sec: number) {
  const s = Math.round(sec), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const mm = String(m).padStart(h ? 2 : 1, "0"), ss = String(r).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function minutes(sec: number) {
  if (sec >= 3600) return `${(sec / 3600).toFixed(1)}시간`;
  return sec >= 60 ? `${Math.round(sec / 60)}분` : `${Math.round(sec)}초`;
}

export const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);
