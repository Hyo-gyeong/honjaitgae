"use client";

import { useEffect, useState } from "react";
import { api, minutes, pct, type Compare } from "@/lib/api";
import { useBehaviors } from "@/lib/useBehaviors";

type Period = "day" | "week" | "month";
const LABEL: Record<Period, [string, string, string]> = {
  day: ["하루", "오늘", "어제"], week: ["주간", "이번 주", "지난주"], month: ["월간", "이번 달", "지난달"],
};
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const rate = (v: number | null) => (v == null ? "–" : v.toFixed(1));

export function ReportsView() {
  const names = useBehaviors();
  const [period, setPeriod] = useState<Period>("week");
  const [end, setEnd] = useState(today);
  const key = `${period}/${end}`;
  const [res, setRes] = useState<{ key: string; data?: Compare; error?: string } | null>(null);
  useEffect(() => {
    api<Compare>(`/reports/compare?period=${period}&end=${end}`)
      .then((data) => setRes({ key, data }))
      .catch((e) => setRes({ key, error: e.message }));
  }, [period, end, key]);
  const data = res?.key === key ? res.data ?? null : null;  // 기간을 바꾸면 이전 결과는 숨긴다
  const error = res?.key === key ? res.error ?? "" : "";

  const [, cur, prev] = LABEL[period];
  const rows = data && names ? data.current.behaviors.map((b, i) => ({ ...b, name: names[i]?.name ?? b.code, prev: data.previous.behaviors[i] }))
    .filter((b) => b.count || b.prev.count).sort((a, b) => (b.per_hour ?? 0) - (a.per_hour ?? 0)) : [];

  return (
    <>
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
      {data && (
        <>
          <div className="kpis">
            <div className="kpi"><small>{cur} 분석 시간</small><b>{minutes(data.current.analyzed_sec)}</b><small>{data.current.from} ~ {data.current.to}</small></div>
            <div className="kpi"><small>{prev} 분석 시간</small><b>{minutes(data.previous.analyzed_sec)}</b><small>{data.previous.from} ~ {data.previous.to}</small></div>
            <div className="kpi"><small>{cur} 쉬는 자세 비율</small><b>{pct(data.current.rest_ratio)}</b></div>
            <div className="kpi"><small>{prev} 쉬는 자세 비율</small><b>{pct(data.previous.rest_ratio)}</b></div>
          </div>
          <section className="card">
            <h3>행동별 1시간당 횟수</h3>
            {rows.length === 0 ? (
              <p className="muted">이 기간에 분석한 영상이 없어요. 영상을 올리면 여기에 모여요.</p>
            ) : (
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
            )}
            <p className="sm muted">이전 기간 기록이 없으면 변화는 &lsquo;비교 불가&rsquo;로 보여요.</p>
          </section>
        </>
      )}
    </>
  );
}
