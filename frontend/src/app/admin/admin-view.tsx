"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Loading } from "@/components/BrowserOnly";
import { SimNote } from "@/components/ReportTabs";
import { api, clock, getAdminToken, pct } from "@/lib/api";
import { useBehaviors } from "@/lib/useBehaviors";

// 수정 보고 한 건. id는 보고 번호, user는 보호자 계정 번호(users.id)
type Report = { id: number; user: string; video_id: string; idx: number; filename: string | null; start: number | null; end: number | null; created_at: string };
type ModelError = Report & { predicted: number | null; prob: number | null; corrected: number | null };
type Flip = Report & { history: (number | null)[] };
type Dense = Omit<Report, "idx" | "start" | "end"> & { recorded_on: string | null; corrected: number; windows: number; ratio: number };
type UserStat = { user: string; reports: number; windows: number; flips: number; dense: number; flip_rate: number; first: string; last: string };
type Summary = {
  simulated: boolean;
  corrections: number;
  pairs: { predicted: string; corrected: string; count: number; users: number }[];
  model_error: ModelError[];
  user_error: {
    summary: { reporters: number; flagged_users: number; flip_users: number; dense_users: number; first: string | null; last: string | null };
    by_user: UserStat[];
    flip: Flip[];
    dense_videos: Dense[];
  };
};

const PAGE = 20;
type Filter = { q: string; user: string; start: string; end: string };
const EMPTY: Filter = { q: "", user: "", start: "", end: "" };
const day = (s: string | null) => (s ? s.slice(0, 10) : "–");
const span = (r: { start: number | null; end: number | null }) => (r.start == null || r.end == null ? "–" : `${clock(r.start)}~${clock(r.end)}`);
const video = (f: string | null) => f ?? "삭제된 영상";

// 20건씩 나눠 보여 주는 쪽 이동 버튼. 목록이 바뀌면 부모가 key로 다시 만든다
function usePage<T>(rows: T[]) {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const cur = Math.min(page, pages - 1);
  const nav = rows.length <= PAGE ? null : (
    <div className="pager">
      <button type="button" className="btn ghost sm" disabled={cur === 0} onClick={() => setPage(cur - 1)}>이전</button>
      <span className="sm muted">{cur + 1} / {pages}쪽 · 전체 {rows.length}건</span>
      <button type="button" className="btn ghost sm" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)}>다음</button>
    </div>
  );
  return { rows: rows.slice(cur * PAGE, (cur + 1) * PAGE), nav };
}

export function AdminView() {
  const names = useBehaviors();
  const router = useRouter();
  const signedIn = Boolean(getAdminToken());
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  // 관리자 토큰은 api()가 붙인다. 만료되면 api()가 관리자 로그인 화면으로 보낸다
  // 검색 조건. 입력 중인 값(form)과 마지막으로 검색한 값(applied)을 나눠, 검색 버튼을 눌러야 다시 집계한다
  const [form, setForm] = useState<Filter>(EMPTY);
  const [applied, setApplied] = useState<Filter>(EMPTY);
  const [seq, setSeq] = useState(0);  // 새로 불러올 때마다 표의 쪽 번호를 1쪽으로 되돌린다
  const load = useCallback(() => {
    const qs = new URLSearchParams(Object.entries(applied).filter(([, v]) => v)).toString();
    api<Summary>(`/admin/summary${qs ? `?${qs}` : ""}`)
      .then((d) => { setData(d); setError(""); setSeq((n) => n + 1); })
      .catch((e) => setError(e.message));
  }, [applied]);
  const filtered = Object.values(applied).some(Boolean);
  useEffect(() => {
    if (!signedIn) router.replace("/login?admin=1");
    else load();
  }, [signedIn, load, router]);

  const name = (code: string | number | null) =>
    code == null ? "판단 보류" : typeof code === "number" ? names?.[code]?.name ?? code : names?.find((b) => b.code === code)?.name ?? code;

  if (!data) return error
    ? <section className="card"><h1>관리자</h1><p className="banner bad" role="alert">{error}</p><div><button type="button" className="btn ghost sm" onClick={load}>다시 불러오기</button></div></section>
    : <Loading />;

  const ue = data.user_error;
  return (
    <>
      <div className="head">
        <div>
          <h1>수정 보고 집계</h1>
          <p className="muted">보호자가 고친 판정을 모아 모델의 약점과 잘못된 입력을 나눠 봐요. 영상은 받지 않아요.</p>
        </div>
        <button type="button" className="btn ghost sm" onClick={load}>새로 고침</button>
      </div>
      <form className="card search" role="search" onSubmit={(e) => { e.preventDefault(); setApplied({ ...form }); }}>
        <label className="field grow">검색어
          <input className="input" type="search" value={form.q} placeholder="보고 번호, 사용자 ID, 영상 이름, 날짜, 행동 이름"
            onChange={(e) => setForm({ ...form, q: e.target.value })} />
        </label>
        <label className="field">사용자 ID
          <input className="input" inputMode="numeric" value={form.user} onChange={(e) => setForm({ ...form, user: e.target.value })} />
        </label>
        <label className="field">보고일 시작
          <input className="input" type="date" value={form.start} max={form.end || undefined} onChange={(e) => setForm({ ...form, start: e.target.value })} />
        </label>
        <label className="field">보고일 끝
          <input className="input" type="date" value={form.end} min={form.start || undefined} onChange={(e) => setForm({ ...form, end: e.target.value })} />
        </label>
        <div className="search-actions">
          <button className="btn sm">검색</button>
          <button type="button" className="btn ghost sm" disabled={!filtered && !Object.values(form).some(Boolean)}
            onClick={() => { setForm(EMPTY); setApplied(EMPTY); }}>초기화</button>
        </div>
        <p className="sm muted search-note">{filtered
          ? `검색 조건에 맞는 보고 ${data.corrections}건으로 아래 지표와 표를 모두 다시 집계했어요.`
          : "검색어는 여러 낱말을 띄어 쓰면 모두 들어간 보고만 찾아요. 예: 보호자03 눕기"}</p>
      </form>
      <div className="kpis">
        <div className="kpi"><small>수정 보고</small><b>{data.corrections}건</b></div>
        <div className="kpi"><small>보고한 보호자</small><b>{ue.summary.reporters}명</b></div>
        <div className="kpi"><small>모델 오류 후보</small><b>{data.model_error.length}건</b></div>
        <div className="kpi"><small>입력 오류 후보 보호자</small><b>{ue.summary.flagged_users}명</b></div>
      </div>
      <section className="card">
        <h3>AI 판정 → 보호자 수정</h3>
        <p className="sm muted">여러 보호자가 같은 방향으로 고친 행동 쌍은 모델이 헷갈리는 행동일 가능성이 커요.</p>
        {data.pairs.length === 0 ? <p className="muted">아직 수정 보고가 없어요.</p> : (
          <div className="scroll-x"><table className="t">
            <thead><tr><th>AI 판정</th><th>보호자 수정</th><th className="num">건수</th><th className="num">보호자 수</th></tr></thead>
            <tbody>{data.pairs.map((p) => (
              <tr key={p.predicted + p.corrected}><td>{name(p.predicted)}</td><td>{name(p.corrected)}</td><td className="num">{p.count}</td><td className="num">{p.users}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </section>
      <ModelErrors key={`m${seq}`} rows={data.model_error} name={name} />
      <UserErrors key={`u${seq}`} ue={ue} name={name} />
      <SimNote show={data.simulated} />
    </>
  );
}

type Namer = (code: string | number | null) => string | number;

function ModelErrors({ rows, name }: { rows: ModelError[]; name: Namer }) {
  const { rows: shown, nav } = usePage(rows);
  return (
    <section className="card">
      <h3>모델 오류 후보</h3>
      <p className="sm muted">AI가 70% 이상 확신했는데 보호자가 다른 행동으로 고친 구간이에요. 최근 보고부터 보여요.</p>
      {rows.length === 0 ? <p className="muted">없어요.</p> : (
        <>
          <div className="scroll-x"><table className="t">
            <thead><tr><th className="num">번호</th><th className="num">사용자 ID</th><th>영상</th><th className="num">구간</th><th>AI 판정</th><th className="num">확률</th><th>보호자 수정</th><th className="num">보고일</th></tr></thead>
            <tbody>{shown.map((r) => (
              <tr key={r.id}>
                <td className="num">{r.id}</td><td className="num">{r.user}</td><td className="sm">{video(r.filename)}</td><td className="num">{span(r)}</td>
                <td>{name(r.predicted)}</td><td className="num">{pct(r.prob)}</td><td>{name(r.corrected)}</td><td className="num">{day(r.created_at)}</td>
              </tr>
            ))}</tbody>
          </table></div>
          {nav}
        </>
      )}
    </section>
  );
}

function UserErrors({ ue, name }: { ue: Summary["user_error"]; name: Namer }) {
  const s = ue.summary;
  // 번복과 영상 대부분 수정을 한 목록으로 합쳐 최근 보고부터 보여 준다
  const detail = [
    ...ue.flip.map((f) => ({ kind: "번복", id: f.id, user: f.user, file: f.filename, at: span(f), what: f.history.map(name).join(" → "), date: f.created_at })),
    ...ue.dense_videos.map((d) => ({ kind: "영상 대부분 수정", id: d.id, user: d.user, file: d.filename, at: "영상 전체", what: `${d.windows}칸 중 ${d.corrected}칸 수정 (${pct(d.ratio)})`, date: d.created_at })),
  ].sort((a, b) => (a.date === b.date ? b.id - a.id : a.date < b.date ? 1 : -1));
  const { rows: shown, nav } = usePage(detail);
  const { rows: users, nav: userNav } = usePage(ue.by_user);
  return (
    <section className="card">
      <h3>사용자 입력 오류 후보</h3>
      <p className="sm muted">같은 구간을 여러 번 다르게 고쳤으면 &lsquo;번복&rsquo;, 분석 칸이 10칸(20초) 이상인 영상에서 절반 이상을 고쳤으면 &lsquo;영상 대부분 수정&rsquo;으로 봐요. 이런 보고는 학습 자료로 쓰기 전에 확인이 필요해요.</p>
      <div className="kpis">
        <div className="kpi"><small>해당 보호자</small><b>{s.flagged_users} / {s.reporters}명</b></div>
        <div className="kpi"><small>번복 구간</small><b>{ue.flip.length}건</b><small>보호자 {s.flip_users}명</small></div>
        <div className="kpi"><small>영상 대부분 수정</small><b>{ue.dense_videos.length}개</b><small>보호자 {s.dense_users}명</small></div>
        <div className="kpi"><small>보고 기간</small><b className="kpi-text">{day(s.first)} ~ {day(s.last)}</b></div>
      </div>
      {ue.by_user.length === 0 ? <p className="muted">없어요.</p> : (
        <>
          <h4>보호자별 지표</h4>
          <div className="scroll-x"><table className="t">
            <thead><tr><th className="num">사용자 ID</th><th className="num">보고 기간</th><th className="num">수정 보고</th><th className="num">고친 구간</th><th className="num">번복 구간</th><th className="num">번복 비율</th><th className="num">영상 대부분 수정</th></tr></thead>
            <tbody>{users.map((u) => (
              <tr key={u.user}>
                <td className="num">{u.user}</td><td className="num">{day(u.first)} ~ {day(u.last)}</td><td className="num">{u.reports}건</td><td className="num">{u.windows}칸</td>
                <td className="num">{u.flips}건</td><td className="num">{pct(u.flip_rate)}</td><td className="num">{u.dense}개</td>
              </tr>
            ))}</tbody>
          </table></div>
          {userNav}
          <h4>보고 내역</h4>
          <div className="scroll-x"><table className="t">
            <thead><tr><th>유형</th><th className="num">번호</th><th className="num">사용자 ID</th><th>영상</th><th className="num">구간</th><th>내용</th><th className="num">보고일</th></tr></thead>
            <tbody>{shown.map((r) => (
              <tr key={r.kind + r.id}>
                <td>{r.kind}</td><td className="num">{r.id}</td><td className="num">{r.user}</td><td className="sm">{video(r.file)}</td>
                <td className="num">{r.at}</td><td>{r.what}</td><td className="num">{day(r.date)}</td>
              </tr>
            ))}</tbody>
          </table></div>
          {nav}
        </>
      )}
    </section>
  );
}
