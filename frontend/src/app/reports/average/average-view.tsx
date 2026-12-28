"use client";

import { useEffect, useState } from "react";
import { Columns, Composition, Heat, split, Trend } from "@/components/Charts";
import { ReportTabs, SimNote } from "@/components/ReportTabs";
import { api, minutes, pct, type Average, type Behavior, type Pooled } from "@/lib/api";
import { useBehaviors } from "@/lib/useBehaviors";

type Kind = "day" | "month" | "year";
const KIND: Record<Kind, string> = { day: "일 평균", month: "월 평균", year: "년 평균" };
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

/** 행동별 1시간당 횟수 막대(쉬는 자세는 나무색, 움직임은 민트색) */
function Rates({ names, s }: { names: Behavior[]; s: Pooled }) {
  const rows = names.map((b, i) => ({ ...b, v: s.behaviors[i].per_hour ?? 0 })).filter((b) => b.v > 0).sort((a, b) => b.v - a.v);
  const top = Math.max(1, ...rows.map((b) => b.v));
  if (!rows.length) return <p className="muted">이 기간에 분석한 영상이 없어요.</p>;
  return (
    <div className="pairs">
      {rows.map((b) => (
        <div key={b.code} className="pair">
          <span>{b.name}</span>
          <div className="pair-bars" role="img" aria-label={`${b.name} 1시간당 ${b.v.toFixed(1)}회`}>
            <i className={b.group === "rest" ? "k-rest" : "k-active"} style={{ width: `${(b.v / top) * 100}%` }} />
          </div>
          <b className="num">{b.v.toFixed(1)}</b>
        </div>
      ))}
    </div>
  );
}

function Kpis({ s, label }: { s: Pooled; label: string }) {
  return (
    <div className="kpis">
      <div className="kpi"><small>기록한 날</small><b>{s.days}일</b><small>{label}</small></div>
      <div className="kpi"><small>하루 평균 분석 시간</small><b>{s.days ? minutes(s.analyzed_sec / s.days) : "–"}</b></div>
      <div className="kpi"><small>쉬는 자세 비율</small><b>{pct(s.rest_ratio)}</b></div>
      <div className="kpi"><small>움직인 시간 비율</small><b>{pct(s.active_ratio)}</b></div>
    </div>
  );
}

export function AverageView() {
  const names = useBehaviors();
  const [kind, setKind] = useState<Kind>("day");
  const [end, setEnd] = useState(today);
  const [res, setRes] = useState<{ end: string; data?: Average; error?: string } | null>(null);
  useEffect(() => {
    api<Average>(`/reports/average?end=${end}`).then((data) => setRes({ end, data })).catch((e) => setRes({ end, error: e.message }));
  }, [end]);
  const data = res?.end === end ? res.data ?? null : null;
  const error = res?.end === end ? res.error ?? "" : "";
  const year = end.slice(0, 4);

  return (
    <>
      <ReportTabs />
      <div className="head">
        <div>
          <h1>{KIND[kind]}</h1>
          <p className="muted">
            {kind === "day" ? "기준일까지 30일 동안 하루를 평균 내면 이렇게 지냈어요."
              : kind === "month" ? `${year}년 달마다 평균을 내 계절에 따른 차이를 봐요.` : `${year}년 1월 1일부터 기준일까지 평균이에요.`}
          </p>
        </div>
        <div className="row">
          <div className="seg" role="group" aria-label="평균 기준">
            {(Object.keys(KIND) as Kind[]).map((k) => (
              <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{KIND[k]}</button>
            ))}
          </div>
          <input className="input" type="date" aria-label="기준일" value={end} max={today()} onChange={(e) => setEnd(e.target.value)} />
        </div>
      </div>

      {error && <div className="banner bad" role="alert">{error}</div>}
      {(!data || !names) && !error && <p className="muted">불러오는 중이에요. 처음 열 때는 1년치 기록을 모으느라 몇 초 걸려요.</p>}
      {data && names && kind === "day" && (
        <>
          <Kpis s={data.day30} label={`${data.series[0].date} ~ ${data.end}`} />
          <section className="card">
            <div className="head"><h3>움직인 시간 비율</h3><p className="sm muted">마지막 큰 점이 기준일이에요.</p></div>
            <Trend values={data.series.map((d) => d.active_ratio)} labels={data.series.map((d) => d.date.slice(5))}
              avg={data.day30.active_ratio} fmt={(v) => pct(v)} />
          </section>
          <section className="card">
            <h3>날짜별로 보낸 시간</h3>
            <Columns unit="분" mark={data.end} items={data.series.map((d) => {
              const t = split(d), n = Number(d.date.slice(8));
              return { key: d.date, label: n % 5 === 1 ? String(n) : "", rest: t.rest / 60, active: t.active / 60, hold: t.hold / 60,
                title: d.analyzed_sec ? `${d.date} 분석 ${minutes(d.analyzed_sec)}, 움직임 ${pct(d.active_ratio)}` : `${d.date} 기록 없음` };
            })} />
          </section>
          <section className="card"><h3>하루 평균 행동 횟수 (1시간당)</h3><Rates names={names} s={data.day30} /></section>
        </>
      )}
      {data && names && kind === "month" && (
        <>
          <section className="card">
            <div className="head"><h3>달마다 보낸 시간의 구성</h3><p className="sm muted">막대는 그 달 분석 시간을 100%로 본 비율이에요.</p></div>
            <Columns unit="%" max={1} mark={data.end.slice(0, 7)} items={data.months.map((m) => {
              const t = split(m), all = m.analyzed_sec || 1;
              return { key: m.month, label: `${Number(m.month.slice(5))}월`, rest: t.rest / all, active: t.active / all, hold: t.hold / all,
                title: m.analyzed_sec ? `${m.month} ${m.days}일 기록, 쉬는 자세 ${pct(m.rest_ratio)}, 움직임 ${pct(m.active_ratio)}` : `${m.month} 기록 없음` };
            })} />
          </section>
          <section className="card">
            <div className="head"><h3>행동별 월 평균 (1시간당 횟수)</h3><p className="sm muted">진한 칸일수록 그 행동이 다른 달보다 많았던 달이에요.</p></div>
            <Heat names={names} months={data.months} />
          </section>
        </>
      )}
      {data && names && kind === "year" && (
        <>
          <Kpis s={data.year} label={`${year}-01-01 ~ ${data.end}`} />
          <section className="card"><h3>올해 보낸 시간의 구성</h3><Composition names={names} s={data.year} /></section>
          <section className="card"><h3>올해 평균 행동 횟수 (1시간당)</h3><Rates names={names} s={data.year} /></section>
        </>
      )}
      {data && <SimNote show={data.simulated} />}
    </>
  );
}
