"use client";

import { useEffect, useState } from "react";
import { Columns, split } from "@/components/Charts";
import { ReportTabs, SimNote } from "@/components/ReportTabs";
import { api, minutes, pct, type Compare, type DayPoint } from "@/lib/api";
import { useBehaviors } from "@/lib/useBehaviors";

type Period = "day" | "week" | "month";
const LABEL: Record<Period, [string, string, string]> = {
  day: ["하루", "오늘", "어제"], week: ["주간", "이번 주", "지난주"], month: ["월간", "이번 달", "지난달"],
};
const WEEKDAY = "일월화수목금토";
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const rate = (v: number | null) => (v == null ? "–" : v.toFixed(1));

export function ReportsView() {
  const names = useBehaviors();
  const [period, setPeriod] = useState<Period>("week");
  const [end, setEnd] = useState(today);
  const key = `${period}/${end}`;
  const [res, setRes] = useState<{ key: string; data?: Compare; days?: DayPoint[]; error?: string } | null>(null);
  useEffect(() => {
    api<Compare>(`/reports/compare?period=${period}&end=${end}`)
      .then(async (data) => {
        // 기간 안의 날짜별 막대(하루 리포트는 막대가 하나라 그리지 않는다)
        const days = period === "day" ? undefined
          : await api<DayPoint[]>(`/reports/daily?first=${data.current.from}&last=${data.current.to}`);
        setRes({ key, data, days });
      })
      .catch((e) => setRes({ key, error: e.message }));
  }, [period, end, key]);
  const data = res?.key === key ? res.data ?? null : null;  // 기간을 바꾸면 이전 결과는 숨긴다
  const days = res?.key === key ? res.days : undefined;
  const error = res?.key === key ? res.error ?? "" : "";

  const [, cur, prev] = LABEL[period];
  const rows = data && names ? data.current.behaviors.map((b, i) => ({ ...b, name: names[i]?.name ?? b.code, group: names[i]?.group, prev: data.previous.behaviors[i] }))
    .filter((b) => b.count || b.prev.count).sort((a, b) => (b.per_hour ?? 0) - (a.per_hour ?? 0)) : [];
  const top = Math.max(1, ...rows.map((b) => Math.max(b.per_hour ?? 0, b.prev.per_hour ?? 0)));

  return (
    <>
      <ReportTabs />
      <div className="head">
        <div>
          <h1>{LABEL[period][0]} 리포트</h1>
          <p className="muted">분석한 날의 길이가 달라도 비교할 수 있게, 분석 시간 1시간당 횟수로 봐요. 이탈 구간은 빠져요.</p>
        </div>
        <div className="row">
          <div className="seg" role="group" aria-label="기간">
            {(Object.keys(LABEL) as Period[]).map((p) => (
              <button key={p} type="button" aria-pressed={period === p} onClick={() => setPeriod(p)}>{LABEL[p][0]}</button>
            ))}
          </div>
          <input className="input" type="date" aria-label="기준일" value={end} max={today()} onChange={(e) => setEnd(e.target.value)} />
        </div>
      </div>

      {error && <div className="banner bad" role="alert">{error}</div>}
      {!data && !error && <p className="muted">불러오는 중이에요.</p>}
      {data && (
        <>
          <div className="kpis">
            <div className="kpi"><small>{cur} 분석 시간</small><b>{minutes(data.current.analyzed_sec)}</b><small>{data.current.from} ~ {data.current.to}</small></div>
            <div className="kpi"><small>{prev} 분석 시간</small><b>{minutes(data.previous.analyzed_sec)}</b><small>{data.previous.from} ~ {data.previous.to}</small></div>
            <div className="kpi"><small>{cur} 쉬는 자세 비율</small><b>{pct(data.current.rest_ratio)}</b></div>
            <div className="kpi"><small>{prev} 쉬는 자세 비율</small><b>{pct(data.previous.rest_ratio)}</b></div>
          </div>

          {days && (
            <section className="card">
              <div className="head">
                <h3>날짜별로 보낸 시간</h3>
                <p className="sm muted">막대 높이는 그날 분석한 시간이에요. 막대에 마우스를 올리면 자세한 값이 보여요.</p>
              </div>
              <Columns unit="분" mark={end} items={days.map((d) => {
                const t = split(d);
                const wd = WEEKDAY[new Date(`${d.date}T00:00:00`).getDay()];
                return {
                  key: d.date, label: period === "week" ? wd : Number(d.date.slice(8)) % 5 === 1 ? String(Number(d.date.slice(8))) : "", sub: period === "week" ? d.date.slice(5) : undefined,
                  rest: t.rest / 60, active: t.active / 60, hold: t.hold / 60,
                  title: d.analyzed_sec ? `${d.date} 분석 ${minutes(d.analyzed_sec)}, 쉬는 자세 ${pct(d.rest_ratio)}, 움직임 ${pct(d.active_ratio)}` : `${d.date} 기록 없음`,
                };
              })} />
            </section>
          )}

          <section className="card">
            <h3>행동별 1시간당 횟수</h3>
            {rows.length === 0 ? (
              <p className="muted">이 기간에 분석한 영상이 없어요. 영상을 올리면 여기에 모여요.</p>
            ) : (
              <>
                <div className="pairs">
                  <div className="legend"><span><i className="k-focus" />{cur}</span><span><i className="pair-prev-key" />{prev}</span></div>
                  {rows.map((b) => (
                    <div key={b.code} className="pair">
                      <span>{b.name}</span>
                      <div className="pair-bars" role="img" aria-label={`${b.name}: ${cur} ${rate(b.per_hour)}회, ${prev} ${rate(b.prev.per_hour)}회`}>
                        <i className={b.group === "rest" ? "k-rest" : "k-active"} style={{ width: `${((b.per_hour ?? 0) / top) * 100}%` }} />
                        <i className="pair-prev" style={{ width: `${((b.prev.per_hour ?? 0) / top) * 100}%` }} />
                      </div>
                      <b className="num">{rate(b.per_hour)}</b>
                    </div>
                  ))}
                </div>
                <table className="t">
                  <thead><tr><th>행동</th><th className="num">{cur}</th><th className="num">{prev}</th><th className="num">변화</th><th className="num">{cur} 시간 비율</th></tr></thead>
                  <tbody>
                    {rows.map((b) => (
                      <tr key={b.code}>
                        <td>{b.name}</td>
                        <td className="num">{rate(b.per_hour)}</td>
                        <td className="num">{rate(b.prev.per_hour)}</td>
                        <td className={`num ${b.change == null ? "" : b.change > 0 ? "up" : "down"}`}>
                          {b.change == null ? "비교 불가" : `${b.change > 0 ? "+" : ""}${Math.round(b.change * 100)}%`}
                        </td>
                        <td className="num">{pct(b.share)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
            <p className="sm muted">이전 기간 기록이 없으면 변화는 &lsquo;비교 불가&rsquo;로 보여요.</p>
          </section>
          <SimNote show={data.current.simulated || data.previous.simulated} />
        </>
      )}
    </>
  );
}
