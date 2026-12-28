"use client";

import { useCallback, useEffect, useState } from "react";
import { SimNote } from "@/components/ReportTabs";
import { api, pct } from "@/lib/api";
import { useBehaviors } from "@/lib/useBehaviors";

type Row = { video_id: string; idx: number; user: string; predicted: number | null; prob: number | null; corrected: number | null; created_at: string };
type Summary = {
  simulated: boolean;
  corrections: number;
  pairs: { predicted: string; corrected: string; count: number; users: number }[];
  model_error: Row[];
  user_error: { flip: { video_id: string; idx: number; history: (number | null)[] }[]; dense_videos: { video_id: string; corrected: number; windows: number }[] };
};

const KEY = "honja-admin-password";

export function AdminView() {
  const names = useBehaviors();
  const [password, setPassword] = useState(() => sessionStorage.getItem(KEY) ?? "");
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  const load = useCallback((t: string) => {
    api<Summary>("/admin/summary", { headers: { "X-Admin-Password": t } })
      .then((d) => { setData(d); setError(""); sessionStorage.setItem(KEY, t); })
      .catch((e) => { setData(null); setError(e.message); });
  }, []);
  useEffect(() => { const t = sessionStorage.getItem(KEY); if (t) load(t); }, [load]);

  const name = (code: string | number | null) =>
    code == null ? "판단 보류" : typeof code === "number" ? names?.[code]?.name ?? code : names?.find((b) => b.code === code)?.name ?? code;

  if (!data) return (
    <form className="card" style={{ maxWidth: 420 }} onSubmit={(e) => { e.preventDefault(); load(password); }}>
      <h1>관리자</h1>
      <label className="field">관리자 비밀번호
        <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
      </label>
      {error && <p className="sm" role="alert">{error}</p>}
      <div><button className="btn" disabled={!password}>들어가기</button></div>
    </form>
  );

  return (
    <>
      <div className="head">
        <div>
          <h1>수정 보고 집계</h1>
          <p className="muted">보호자가 고친 판정을 모아 모델의 약점과 잘못된 입력을 나눠 봐요. 영상은 받지 않아요.</p>
        </div>
        <button type="button" className="btn ghost sm" onClick={() => load(password)}>새로 고침</button>
      </div>
      <div className="kpis">
        <div className="kpi"><small>수정 보고</small><b>{data.corrections}건</b></div>
        <div className="kpi"><small>모델 오류 후보</small><b>{data.model_error.length}건</b></div>
        <div className="kpi"><small>번복된 수정</small><b>{data.user_error.flip.length}건</b></div>
        <div className="kpi"><small>수정이 몰린 영상</small><b>{data.user_error.dense_videos.length}개</b></div>
      </div>
      <section className="card">
        <h3>AI 판정 → 보호자 수정</h3>
        <p className="sm muted">여러 보호자가 같은 방향으로 고친 행동 쌍은 모델이 헷갈리는 행동일 가능성이 커요.</p>
        {data.pairs.length === 0 ? <p className="muted">아직 수정 보고가 없어요.</p> : (
          <table className="t">
            <thead><tr><th>AI 판정</th><th>보호자 수정</th><th className="num">건수</th><th className="num">보호자 수</th></tr></thead>
            <tbody>{data.pairs.map((p) => (
              <tr key={p.predicted + p.corrected}><td>{name(p.predicted)}</td><td>{name(p.corrected)}</td><td className="num">{p.count}</td><td className="num">{p.users}</td></tr>
            ))}</tbody>
          </table>
        )}
      </section>
      <div className="grid2">
        <section className="card">
          <h3>모델 오류 후보</h3>
          <p className="sm muted">AI가 70% 이상 확신했는데 고쳐진 구간이에요.</p>
          {data.model_error.length === 0 ? <p className="muted">없어요.</p> : (
            <table className="t"><tbody>{data.model_error.map((r) => (
              <tr key={r.video_id + r.idx}><td>{name(r.predicted)} {pct(r.prob)}</td><td>{name(r.corrected)}</td><td className="sm muted">{r.created_at.slice(0, 10)}</td></tr>
            ))}</tbody></table>
          )}
        </section>
        <section className="card">
          <h3>사용자 입력 오류 후보</h3>
          <p className="sm muted">같은 구간을 다르게 여러 번 고쳤거나, 한 영상의 절반 이상을 고친 경우예요.</p>
          {data.user_error.flip.length + data.user_error.dense_videos.length === 0 ? <p className="muted">없어요.</p> : (
            <table className="t"><tbody>
              {data.user_error.flip.map((f) => (
                <tr key={f.video_id + f.idx}><td>번복</td><td>{f.history.map(name).join(" → ")}</td></tr>
              ))}
              {data.user_error.dense_videos.map((d) => (
                <tr key={d.video_id}><td>수정 집중</td><td>{d.corrected} / {d.windows}칸</td></tr>
              ))}
            </tbody></table>
          )}
        </section>
      </div>
      <SimNote show={data.simulated} />
    </>
  );
}
