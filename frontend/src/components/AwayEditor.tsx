"use client";

import { REASONS, type Away, type Reason } from "@/lib/api";

// "분:초" 또는 "시:분:초" 입력을 초로 바꾼다
const toSec = (v: string) => v.split(":").reduce((s, p) => s * 60 + Number(p || 0), 0);
const toText = (s: number) => {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = Math.round(s % 60);
  return (h ? `${h}:${String(m).padStart(2, "0")}` : `${m}`) + `:${String(r).padStart(2, "0")}`;
};

export function AwayEditor({ value, onChange }: { value: Away[]; onChange: (v: Away[]) => void }) {
  const set = (i: number, patch: Partial<Away>) => onChange(value.map((a, j) => (j === i ? { ...a, ...patch } : a)));
  return (
    <div className="card">
      <div>
        <h3>이탈 구간</h3>
        <p className="sm muted">산책·병원처럼 반려견이 집에 없던 시간은 분석과 리포트에서 빠져요.</p>
      </div>
      {value.map((a, i) => (
        <div key={`${i}-${a.start}-${a.end}`} className="row">
          <label className="field">시작<input className="input" defaultValue={toText(a.start)} size={7}
            onBlur={(e) => set(i, { start: toSec(e.target.value) })} /></label>
          <label className="field">끝<input className="input" defaultValue={toText(a.end)} size={7}
            onBlur={(e) => set(i, { end: toSec(e.target.value) })} /></label>
          <label className="field">사유
            <select className="input" value={a.reason} onChange={(e) => set(i, { reason: e.target.value as Reason })}>
              {Object.entries(REASONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <button type="button" className="btn ghost sm" style={{ alignSelf: "flex-end" }}
            onClick={() => onChange(value.filter((_, j) => j !== i))}>삭제</button>
        </div>
      ))}
      {value.some((a) => a.end <= a.start) && <p className="sm" role="alert">끝 시각은 시작보다 뒤여야 해요.</p>}
      <div><button type="button" className="btn ghost sm"
        onClick={() => onChange([...value, { start: 0, end: 60, reason: "walk" }])}>구간 추가</button></div>
    </div>
  );
}
