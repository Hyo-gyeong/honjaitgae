"use client";

import { useEffect, useState } from "react";
import { Dots } from "@/components/Charts";
import { ReportTabs, SimNote } from "@/components/ReportTabs";
import { api, minutes, pct, type DayCompare, type Pooled } from "@/lib/api";
import { charSrc, loadProfile } from "@/lib/profile";
import { useBehaviors } from "@/lib/useBehaviors";

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const perDay = (s: Pooled) => (s.days ? s.analyzed_sec / s.days : null);
const gap = (a: number | null, b: number | null) => (a == null || b == null ? null : a - b);

export function CompareView() {
  const names = useBehaviors();
  const profile = loadProfile();
  const [day, setDay] = useState(today);
  const [res, setRes] = useState<{ day: string; data?: DayCompare; error?: string } | null>(null);
  useEffect(() => {
    api<DayCompare>(`/reports/day?day=${day}`).then((data) => setRes({ day, data })).catch((e) => setRes({ day, error: e.message }));
  }, [day]);
  const data = res?.day === day ? res.data ?? null : null;
  const error = res?.day === day ? res.error ?? "" : "";
  const empty = data != null && data.day.analyzed_sec === 0;
  const quiet = data != null && !empty && data.insights.length === 0;
  const act = data ? gap(data.day.active_ratio, data.day30.active_ratio) : null;

  return (
    <>
      <ReportTabs />
      <div className="head">
        <div>
          <h1>날짜 비교</h1>
          <p className="muted">고른 날을 직전 30일, 이번 달, 올해 평균과 나란히 봐요. 평균에는 고른 날이 들어가지 않아요.</p>
        </div>
        <label className="field">비교할 날
          <input className="input" type="date" value={day} max={today()} onChange={(e) => setDay(e.target.value || today())} />
        </label>
      </div>

      {error && <div className="banner bad" role="alert">{error}</div>}
      {(!data || !names) && !error && <p className="muted">불러오는 중이에요. 처음 열 때는 1년치 기록을 모으느라 몇 초 걸려요.</p>}
      {data && names && (
        <>
          <section className="note" aria-labelledby="note-title">
            <img className="light-only" src={charSrc(profile.breed, empty ? "neutral" : quiet ? "smile" : "puzzled")} alt="" />
            <img className="dark-only" src={charSrc(profile.breed, empty ? "neutral" : quiet ? "smile" : "puzzled", true)} alt="" />
            <div className="note-bubble">
              <h2 id="note-title">{data.date} {profile.name}의 특이점</h2>
              {empty ? <p>이 날 분석한 영상이 없어요. 홈에서 이 날짜로 영상을 올리면 평균과 비교해 드려요.</p>
                : quiet ? <p>평소와 비슷한 하루였어요. 직전 7일·30일 평균과 비교해 눈에 띄는 변화가 없어요.</p>
                : <ul>{data.insights.map((x, i) => <li key={i} data-rule={x.rule}>{x.text}</li>)}</ul>}
              <p className="sm muted">AI 판정으로 센 관찰 기록이에요. 건강 상태를 진단하지 않아요.</p>
            </div>
          </section>

          <div className="kpis">
            <div className="kpi"><small>분석한 시간</small><b>{minutes(data.day.analyzed_sec)}</b>
              <small>30일 하루 평균 {perDay(data.day30) == null ? "–" : minutes(perDay(data.day30)!)}</small></div>
            <div className="kpi"><small>쉬는 자세 비율</small><b>{pct(data.day.rest_ratio)}</b><small>30일 평균 {pct(data.day30.rest_ratio)}</small></div>
            <div className="kpi"><small>움직인 시간 비율</small><b>{pct(data.day.active_ratio)}</b>
              <small>{act == null ? "30일 평균 " + pct(data.day30.active_ratio) : `30일 평균보다 ${Math.abs(Math.round(act * 100))}%p ${act >= 0 ? "높음" : "낮음"}`}</small></div>
            <div className="kpi"><small>판단 보류</small><b>{minutes(data.day.hold_sec)}</b></div>
          </div>

          {!empty && (
            <section className="card">
              <h3>행동별 1시간당 횟수</h3>
              <Dots rows={names.map((b, i) => ({
                code: b.code, name: b.name, day: data.day.behaviors[i].per_hour,
                d30: data.day30.behaviors[i].per_hour, month: data.month.behaviors[i].per_hour, year: data.year.behaviors[i].per_hour,
              })).filter((r) => (r.day ?? 0) > 0 || (r.d30 ?? 0) > 0)} />
              <table className="t">
                <thead><tr><th>행동</th><th className="num">고른 날</th><th className="num">직전 30일</th><th className="num">이번 달</th><th className="num">올해</th></tr></thead>
                <tbody>
                  {names.map((b, i) => {
                    const v = [data.day, data.day30, data.month, data.year].map((s) => s.behaviors[i].per_hour);
                    if (!v.some((x) => x)) return null;
                    return <tr key={b.code}><td>{b.name}</td>{v.map((x, j) => <td key={j} className="num">{x == null ? "–" : x.toFixed(1)}</td>)}</tr>;
                  })}
                </tbody>
              </table>
            </section>
          )}
          <SimNote show={data.simulated} />
        </>
      )}
    </>
  );
}
