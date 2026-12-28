// 리포트용 작은 차트. 의존성 없이 HTML·SVG로 그린다. 색: 쉬기 wood-soft, 움직임 mint, 판단 보류 lemon
import type { Behavior, Pooled } from "@/lib/api";

const REST = new Set(["BODYLOWER", "LYING", "SIT"]);

export type Column = { key: string; label: string; sub?: string; rest: number; active: number; hold: number; title: string };

/** 날짜·달별 쌓인 막대. value가 분이면 높이는 최댓값 기준, 비율이면 100% 기준 */
export function Columns({ items, max, unit, mark }: { items: Column[]; max?: number; unit: string; mark?: string }) {
  const top = max ?? Math.max(1, ...items.map((c) => c.rest + c.active + c.hold));
  return (
    <div className="cols-wrap">
      <span className="sm muted">{unit === "%" ? "100%" : `${Math.round(top)}${unit}`}</span>
      <div className="cols" role="list">
        {items.map((c) => {
          const h = (v: number) => `${(v / top) * 100}%`;
          return (
            <div key={c.key} className="col" role="listitem" title={c.title} aria-label={c.title} data-mark={c.key === mark || undefined}>
              <div className="stack">
                <i className="k-hold" style={{ height: h(c.hold) }} />
                <i className="k-active" style={{ height: h(c.active) }} />
                <i className="k-rest" style={{ height: h(c.rest) }} />
              </div>
              <small>{c.label}</small>
              {c.sub && <small className="muted">{c.sub}</small>}
            </div>
          );
        })}
      </div>
      <div className="legend">
        <span><i className="k-rest" />쉬는 자세</span><span><i className="k-active" />움직임</span><span><i className="k-hold" />판단 보류</span>
      </div>
    </div>
  );
}

/** 요약 하나를 쉬기·움직임·보류 시간으로 나눈다 */
export function split(s: Pooled) {
  const rest = s.behaviors.filter((b) => REST.has(b.code)).reduce((a, b) => a + b.sec, 0);
  const all = s.behaviors.reduce((a, b) => a + b.sec, 0);
  return { rest, active: all - rest, hold: s.hold_sec };
}

/** 30일 추이 꺾은선. 값이 없는 날은 선을 끊고, 기준선(평균)을 점선으로 그린다 */
export function Trend({ values, labels, avg, fmt }: { values: (number | null)[]; labels: string[]; avg: number | null; fmt: (v: number) => string }) {
  const W = 600, H = 150, P = 8;
  const nums = values.filter((v): v is number => v != null);
  const hi = Math.max(...nums, avg ?? 0) * 1.15 || 1;
  const x = (i: number) => P + (i * (W - 2 * P)) / Math.max(1, values.length - 1);
  const y = (v: number) => H - P - (v / hi) * (H - 2 * P);
  const segs: string[] = [];
  let cur = "";
  values.forEach((v, i) => {
    if (v == null) { if (cur) segs.push(cur); cur = ""; return; }
    cur += `${cur ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  });
  if (cur) segs.push(cur);
  return (
    <figure className="trend">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`최근 ${values.length}일 추이, 평균 ${avg == null ? "없음" : fmt(avg)}`}>
        {avg != null && <line x1={P} x2={W - P} y1={y(avg)} y2={y(avg)} className="trend-avg" />}
        {segs.map((d, i) => <path key={i} d={d} className="trend-line" />)}
        {values.map((v, i) => v != null && <circle key={i} cx={x(i)} cy={y(v)} r={i === values.length - 1 ? 4.5 : 2.5} className={i === values.length - 1 ? "trend-last" : "trend-dot"}><title>{`${labels[i]} ${fmt(v)}`}</title></circle>)}
      </svg>
      <figcaption className="axis"><span>{labels[0]}</span><span>점선: 30일 평균 {avg == null ? "–" : fmt(avg)}</span><span>{labels[labels.length - 1]}</span></figcaption>
    </figure>
  );
}

/** 행동 × 달 표. 칸이 진할수록 그 달 1시간당 횟수가 그 행동의 다른 달보다 많다 */
export function Heat({ names, months }: { names: Behavior[]; months: (Pooled & { month: string })[] }) {
  return (
    <div className="heat-wrap">
      <table className="heat">
        <thead><tr><th>행동</th>{months.map((m) => <th key={m.month} className="num">{Number(m.month.slice(5))}월</th>)}</tr></thead>
        <tbody>
          {names.map((b, i) => {
            const vals = months.map((m) => m.behaviors[i].per_hour);
            const nums = vals.filter((v): v is number => v != null);
            const lo = Math.min(...nums), hi = Math.max(...nums);
            return (
              <tr key={b.code}>
                <th scope="row">{b.name}</th>
                {vals.map((v, j) => {
                  const t = v == null || hi === lo ? 0 : (v - lo) / (hi - lo);
                  return <td key={j} className="num" style={{ background: `color-mix(in srgb, var(--${b.group === "rest" ? "wood" : "mint"}) ${Math.round(8 + t * 52)}%, var(--surface))` }}>{v == null ? "–" : v.toFixed(1)}</td>;
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** 올해 시간 구성. 쉬는 자세는 나무색, 움직임은 민트색 계열 */
export function Composition({ names, s }: { names: Behavior[]; s: Pooled }) {
  const items = names.map((b, i) => ({ ...b, share: s.behaviors[i].share ?? 0 })).filter((b) => b.share > 0)
    .sort((a, b) => (a.group === b.group ? b.share - a.share : a.group === "rest" ? -1 : 1));
  const hold = s.analyzed_sec ? s.hold_sec / s.analyzed_sec : 0;
  const tone = (b: { group: string }, k: number) => `color-mix(in srgb, var(--${b.group === "rest" ? "wood" : "mint"}) ${90 - k * 9}%, var(--surface))`;
  let r = 0, a = 0;
  const colored = items.map((b) => ({ ...b, color: tone(b, b.group === "rest" ? r++ : a++) }));
  return (
    <div className="comp">
      <div className="comp-bar" role="img" aria-label="올해 행동 시간 구성">
        {colored.map((b) => <i key={b.code} style={{ width: `${b.share * 100}%`, background: b.color }} title={`${b.name} ${(b.share * 100).toFixed(1)}%`} />)}
        <i className="k-hold" style={{ width: `${hold * 100}%` }} title={`판단 보류 ${(hold * 100).toFixed(1)}%`} />
      </div>
      <ul className="comp-list">
        {colored.map((b) => <li key={b.code}><i style={{ background: b.color }} />{b.name}<b>{(b.share * 100).toFixed(1)}%</b></li>)}
        <li><i className="k-hold" />판단 보류<b>{(hold * 100).toFixed(1)}%</b></li>
      </ul>
    </div>
  );
}

export type DotRow = { code: string; name: string; day: number | null; d30: number | null; month: number | null; year: number | null };

/** 선택한 날(점)과 평균 세 개(눈금)를 행동마다 한 줄에 놓는다. 행동마다 눈금 범위가 다르다 */
export function Dots({ rows }: { rows: DotRow[] }) {
  return (
    <div className="dots">
      <div className="legend">
        <span><i className="dot-day" />선택한 날</span><span><i className="tick-d30" />직전 30일</span>
        <span><i className="tick-month" />이번 달</span><span><i className="tick-year" />올해</span>
      </div>
      {rows.map((r) => {
        const hi = Math.max(r.day ?? 0, r.d30 ?? 0, r.month ?? 0, r.year ?? 0) * 1.15 || 1;
        const at = (v: number | null) => (v == null ? undefined : { left: `${(v / hi) * 100}%` });
        return (
          <div key={r.code} className="dots-row">
            <span>{r.name}</span>
            <div className="dots-track" role="img" aria-label={`${r.name}: 선택한 날 ${r.day?.toFixed(1) ?? "기록 없음"}회, 30일 평균 ${r.d30?.toFixed(1) ?? "–"}회`}>
              {r.year != null && <i className="tick-year" style={at(r.year)} />}
              {r.month != null && <i className="tick-month" style={at(r.month)} />}
              {r.d30 != null && <i className="tick-d30" style={at(r.d30)} />}
              {r.day != null && <i className="dot-day" style={at(r.day)} />}
            </div>
            <b className="num">{r.day == null ? "–" : r.day.toFixed(1)}</b>
          </div>
        );
      })}
      <p className="sm muted">숫자는 선택한 날의 1시간당 횟수예요. 행동마다 눈금 범위가 달라서 위치로는 평균보다 많은지 적은지만 보세요.</p>
    </div>
  );
}
