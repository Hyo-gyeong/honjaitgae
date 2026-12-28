"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AwayEditor } from "@/components/AwayEditor";
import { ConfirmDelete } from "@/components/ConfirmDelete";
import { api, clock, minutes, pct, REASONS, type Away, type Video, type Win } from "@/lib/api";
import { callName, charSrc, loadProfile } from "@/lib/profile";
import { useBehaviors } from "@/lib/useBehaviors";

const finalLabel = (w: Win) => (w.user_label ?? (w.hold ? null : w.label));

export function VideoView() {
  const { id } = useParams<{ id: string }>();
  const names = useBehaviors();
  const profile = loadProfile();
  const [video, setVideo] = useState<Video | null>(null);
  const [error, setError] = useState("");
  const [focus, setFocus] = useState<number | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const router = useRouter();
  const [asking, setAsking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const remove = async () => {
    setDeleting(true);
    try {
      await api(`/videos/${id}`, { method: "DELETE" });
      router.push("/");
    } catch (e) {
      setDeleting(false);
      setAsking(false);
      setError((e as Error).message);
    }
  };
  const confirm = <ConfirmDelete open={asking} count={1} busy={deleting} onCancel={() => setAsking(false)} onConfirm={remove} />;

  const load = useCallback(() => api<Video>(`/videos/${id}`).then(setVideo).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (video?.status !== "processing") return;
    const t = setTimeout(load, 2000);
    return () => clearTimeout(t);
  }, [video, load]);

  if (error) return <div className="banner bad" role="alert">{error}</div>;
  if (!video || !names) return <p className="muted">불러오는 중이에요.</p>;
  const name = (i: number | null) => (i == null ? "판단 보류" : names[i]?.name ?? String(i));

  if (video.status === "processing") return (
    <div className="card" style={{ alignItems: "center", textAlign: "center" }}>
      <img className="light-only" src={charSrc(profile.breed, "puzzled")} width={120} height={120} alt="" />
      <img className="dark-only" src={charSrc(profile.breed, "puzzled", true)} width={120} height={120} alt="" />
      <h2>{video.filename} 분석 중</h2>
      <div className="progress" style={{ width: "100%", maxWidth: 420 }}><i style={{ width: `${Math.round(video.progress * 100)}%` }} /></div>
      <p className="sm muted">이 화면을 닫아도 분석은 계속돼요.</p>
    </div>
  );
  if (video.status === "failed") return (
    <>
      <div className="banner bad" role="alert">분석하지 못했어요. {video.error} 다른 영상으로 다시 올려 주세요.</div>
      <div className="row"><button type="button" className="btn ghost sm" onClick={() => setAsking(true)}>이 기록 삭제</button></div>
      {confirm}
    </>
  );

  const s = video.summary!;
  const seen = s.behaviors.map((b, i) => ({ ...b, i })).filter((b) => b.count > 0).sort((a, b) => b.sec - a.sec);
  const top = Math.max(...seen.map((b) => b.sec), 1);
  const win = sel == null ? null : video.windows[sel];

  return (
    <>
      <div className="head">
        <div>
          <h1>{video.recorded_on} 기록</h1>
          <p className="muted">{video.filename}, 길이 {clock(video.duration ?? 0)}</p>
        </div>
        <button type="button" className="btn ghost sm" onClick={() => setAsking(true)}>이 기록 삭제</button>
      </div>
      {confirm}

      <div className="kpis">
        <div className="kpi"><small>분석한 시간</small><b>{minutes(s.analyzed_sec)}</b></div>
        <div className="kpi"><small>쉬는 자세 비율</small><b>{pct(s.rest_ratio)}</b></div>
        <div className="kpi"><small>판단 보류</small><b>{minutes(s.hold_sec)}</b></div>
        <div className="kpi"><small>판정 불가·이탈</small><b>{minutes(s.away_sec + s.missing_sec)}</b></div>
      </div>

      <section className="card">
        <div className="head">
          <h3>행동 타임라인</h3>
          <p className="sm muted">칸 하나는 2초예요. 눌러서 장면 판정을 확인하세요.</p>
        </div>
        <div className="row" role="group" aria-label="관심 행동">
          <button type="button" className="chip" aria-pressed={focus == null} onClick={() => setFocus(null)}>전체</button>
          {seen.map((b) => (
            <button key={b.code} type="button" className="chip" aria-pressed={focus === b.i} onClick={() => setFocus(b.i)}>
              {names[b.i].name}
            </button>
          ))}
        </div>
        <Timeline windows={video.windows} focus={focus} sel={sel} onSelect={setSel} group={(i) => names[i]?.group} name={name} />
        <div className="axis"><span>0:00</span><span>{clock((video.duration ?? 0) / 2)}</span><span>{clock(video.duration ?? 0)}</span></div>
        <div className="legend">
          {focus == null ? <>
            <span><i className="k-rest" />쉬는 자세</span><span><i className="k-active" />움직임</span>
            <span><i className="k-hold" />판단 보류</span><span><i className="k-missing" />판정 불가</span><span><i className="k-away" />이탈</span>
          </> : <span><i className="k-focus" />{names[focus].name}</span>}
        </div>
      </section>

      {win && <WindowPanel key={win.idx} video={video} win={win} name={name} labels={names.map((b) => b.name)} onSaved={load} />}

      <div className="grid2">
        <section className="card">
          <h3>행동별 시간</h3>
          {seen.length === 0 ? <p className="muted">분석한 구간이 없어요.</p> : seen.map((b) => (
            <div key={b.code} style={{ display: "grid", gridTemplateColumns: "96px 1fr 64px", gap: 8, alignItems: "center" }}>
              <span className="sm">{names[b.i].name}</span>
              <div className={`bar${names[b.i].group === "active" ? " mint" : ""}`}><i style={{ width: `${(b.sec / top) * 100}%` }} /></div>
              <span className="sm num">{b.count}회</span>
            </div>
          ))}
        </section>
        <AwaySection video={video} onSaved={load} />
      </div>
      <p className="sm muted">AI 판정은 참고용이에요. {callName(profile.name)}의 건강이나 감정을 진단하지 않아요.</p>
    </>
  );
}

function Timeline({ windows, focus, sel, onSelect, group, name }: {
  windows: Win[]; focus: number | null; sel: number | null; onSelect: (i: number) => void;
  group: (i: number) => string | undefined; name: (i: number | null) => string;
}) {
  const cls = (w: Win) => {
    if (w.kind !== "analyze") return `k-${w.kind}`;
    const l = finalLabel(w);
    if (focus != null) return l === focus ? "k-focus" : "k-dim";
    if (l == null) return "k-hold";
    return group(l) === "rest" ? "k-rest" : "k-active";
  };
  const label = (w: Win) => `${clock(w.start)}–${clock(w.end)} ${w.kind === "away" ? "이탈" : w.kind === "missing" ? "판정 불가" : name(finalLabel(w))}`;
  return (
    <div className="tl">
      {windows.map((w) => (
        <button key={w.idx} type="button" className={cls(w)} title={label(w)} aria-label={label(w)}
          aria-pressed={sel === w.idx} onClick={() => onSelect(w.idx)} />
      ))}
    </div>
  );
}

function WindowPanel({ video, win, name, labels, onSaved }: {
  video: Video; win: Win; name: (i: number | null) => string; labels: string[]; onSaved: () => void;
}) {
  const [pick, setPick] = useState<string>(win.user_label == null ? "" : String(win.user_label));
  const [msg, setMsg] = useState("");
  const save = async (label: number | null) => {
    try {
      await api(`/videos/${video.id}/windows/${win.idx}/correction`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label }),
      });
      setMsg(label == null ? "수정을 취소했어요." : "수정했어요. 관리자에게도 전달됐어요.");
      onSaved();
    } catch (e) {
      setMsg((e as Error).message);
    }
  };
  if (win.kind !== "analyze") return (
    <section className="card"><h3>{clock(win.start)}–{clock(win.end)}</h3>
      <p className="muted">{win.kind === "away" ? "이탈 구간이라 분석에서 뺐어요." : "반려견이 충분히 보이지 않거나 이어진 장면이 짧아서 이 칸은 판정하지 못했어요."}</p></section>
  );
  return (
    <section className="card">
      <div className="head">
        <h3>{clock(win.start)}–{clock(win.end)} 장면 판정</h3>
        {win.hold && win.user_label == null && <span className="chip warn">확신이 낮아 판단을 보류했어요</span>}
      </div>
      <div className="grid2">
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <p className="sm muted">AI가 본 행동</p>
          {win.top3.map(([c, p]) => (
            <div key={c} style={{ display: "grid", gridTemplateColumns: "96px 1fr 44px", gap: 8, alignItems: "center" }}>
              <span className="sm">{name(c)}</span>
              <div className="bar mint"><i style={{ width: `${p * 100}%` }} /></div>
              <span className="sm num">{pct(p)}</span>
            </div>
          ))}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <label className="field">실제 행동이 다르면 고쳐 주세요
            <select className="input" value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">선택</option>
              {labels.map((l, i) => <option key={l} value={i}>{l}</option>)}
            </select>
          </label>
          <div className="row">
            <button type="button" className="btn sm" disabled={pick === ""} onClick={() => save(Number(pick))}>판정 수정</button>
            {win.user_label != null && <button type="button" className="btn ghost sm" onClick={() => save(null)}>수정 취소</button>}
          </div>
          {msg && <p className="sm" role="status">{msg}</p>}
          {finalLabel(win) != null && <p className="sm muted">{name(finalLabel(win))} 가이드는 출처를 검토한 뒤 이곳에 보여 드릴 예정이에요.</p>}
        </div>
      </div>
    </section>
  );
}

function AwaySection({ video, onSaved }: { video: Video; onSaved: () => void }) {
  const [away, setAway] = useState<Away[]>(video.away);
  const [msg, setMsg] = useState("");
  const dirty = useMemo(() => JSON.stringify(away) !== JSON.stringify(video.away), [away, video.away]);
  const save = async () => {
    try {
      await api(`/videos/${video.id}/away`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(away) });
      setMsg("이탈 구간을 저장했어요.");
      onSaved();
    } catch (e) {
      setMsg((e as Error).message);
    }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <AwayEditor value={away} onChange={setAway} />
      <div className="row">
        <button type="button" className="btn sm" disabled={!dirty || away.some((a) => a.end <= a.start)} onClick={save}>이탈 구간 저장</button>
        {msg && <span className="sm" role="status">{msg}</span>}
        {video.away.length > 0 && <span className="sm muted">현재 {video.away.map((a) => REASONS[a.reason]).join(", ")}</span>}
      </div>
    </div>
  );
}
