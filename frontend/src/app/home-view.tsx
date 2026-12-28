"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AwayEditor } from "@/components/AwayEditor";
import { ConfirmDelete } from "@/components/ConfirmDelete";
import { api, API_URL, clock, type Away, type VideoItem } from "@/lib/api";
import { callName, charSrc, loadProfile } from "@/lib/profile";

const STATUS = { processing: "분석 중", done: "완료", failed: "실패" };
const STEP = 7;  // 한 번에 더 보여 줄 날짜 수
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

export function HomeView() {
  const router = useRouter();
  const profile = loadProfile();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [day, setDay] = useState(today);
  const [away, setAway] = useState<Away[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [videos, setVideos] = useState<VideoItem[] | null>(null);
  const [shown, setShown] = useState(STEP);
  const [jump, setJump] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [asking, setAsking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    api<VideoItem[]>("/videos").then(setVideos).catch((e) => setError(e.message));
  }, []);

  // 촬영한 날별로 묶는다(최근 날짜부터). 날짜를 고르면 그날만 보여 준다
  const groups = new Map<string, VideoItem[]>();
  for (const v of videos ?? []) groups.set(v.recorded_on, [...(groups.get(v.recorded_on) ?? []), v]);
  const dates = [...groups.keys()].sort().reverse();
  const visible = jump ? dates.filter((d) => d === jump) : dates.slice(0, shown);
  const toggle = (id: string) => setPicked((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const toggleDay = (list: VideoItem[], on: boolean) => setPicked((p) => {
    const n = new Set(p);
    for (const v of list) if (v.status !== "processing") { if (on) n.add(v.id); else n.delete(v.id); }
    return n;
  });

  const remove = async () => {
    setDeleting(true);
    const ids = [...picked];
    const failed: string[] = [];
    for (const id of ids) {
      try { await api(`/videos/${id}`, { method: "DELETE" }); } catch { failed.push(id); }
    }
    setVideos((vs) => (vs ?? []).filter((v) => !ids.includes(v.id) || failed.includes(v.id)));
    setPicked(new Set(failed));
    setDeleting(false);
    setAsking(false);
    setNotice(failed.length ? `${ids.length - failed.length}개를 삭제했고 ${failed.length}개는 삭제하지 못했어요. 분석 중인 영상은 끝난 뒤 다시 시도해 주세요.` : `영상 기록 ${ids.length}개를 삭제했어요.`);
  };

  const pick = (f?: File) => {
    if (!f) return;
    if (!/\.(mp4|mov|m4v)$/i.test(f.name)) return setError("MP4 영상 파일을 골라 주세요.");
    setError("");
    setFile(f);
  };

  const start = async () => {
    if (!file) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("recorded_on", day);
    form.append("away", JSON.stringify(away));
    try {
      const { id } = await api<{ id: string }>("/videos", { method: "POST", body: form });
      router.push(`/videos/${id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <>
      <div className="head">
        <div>
          <h1>{callName(profile.name)}, 오늘은 어떻게 지냈어?</h1>
          <p className="muted">집에서 찍은 영상을 올리면 행동 기록과 하루 요약으로 바꿔 드려요.</p>
        </div>
      </div>

      <div
        className="drop" data-over={over} role="button" tabIndex={0}
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}
      >
        <img className="light-only" src={charSrc(profile.breed, file ? "smile" : "neutral")} alt="" />
        <img className="dark-only" src={charSrc(profile.breed, file ? "smile" : "neutral", true)} alt="" />
        <h2>{file ? file.name : "MP4 영상을 끌어다 놓으세요"}</h2>
        <p className="sm muted">{file ? `${(file.size / 1048576).toFixed(1)}MB · 다른 영상을 고르려면 누르세요` : "또는 눌러서 파일을 고르세요. 영상은 분석이 끝나면 지워져요."}</p>
        <input ref={input} type="file" accept="video/mp4,video/quicktime,.mp4,.mov,.m4v" hidden onChange={(e) => pick(e.target.files?.[0])} />
      </div>

      <div className="grid2">
        <div className="card">
          <h3>촬영한 날</h3>
          <label className="field">하루·주간 리포트에 이 날짜로 모여요
            <input className="input" type="date" value={day} max={today()} onChange={(e) => setDay(e.target.value)} />
          </label>
        </div>
        <AwayEditor value={away} onChange={setAway} />
      </div>

      {error && <div className="banner bad" role="alert">{error}</div>}
      <div className="row">
        <button type="button" className="btn" disabled={!file || busy || away.some((a) => a.end <= a.start)} onClick={start}>
          {busy ? "올리는 중" : "분석 시작"}
        </button>
        <span className="sm muted">분석 서버 {API_URL}</span>
      </div>

      <section className="card">
        <div className="head">
          <h3>지난 분석</h3>
          <div className="row">
            <label className="field">날짜로 찾기
              <input className="input" type="date" value={jump} max={today()} onChange={(e) => setJump(e.target.value)} />
            </label>
            {jump && <button type="button" className="btn ghost sm" onClick={() => setJump("")}>전체 보기</button>}
          </div>
        </div>
        {notice && <div className="banner info" role="status">{notice}</div>}
        {picked.size > 0 && (
          <div className="row pick-bar">
            <span className="sm">{picked.size}개 선택함</span>
            <button type="button" className="btn danger sm" onClick={() => setAsking(true)}>선택한 기록 삭제</button>
            <button type="button" className="btn ghost sm" onClick={() => setPicked(new Set())}>선택 해제</button>
          </div>
        )}
        {videos === null ? <p className="muted">불러오는 중이에요.</p> : videos.length === 0 ? (
          <p className="muted">아직 분석한 영상이 없어요. 첫 영상을 올려 보세요.</p>
        ) : visible.length === 0 ? (
          <p className="muted">{jump} 에 촬영한 영상이 없어요. 다른 날짜를 고르거나 전체 보기를 누르세요.</p>
        ) : (
          <>
            {visible.map((d) => {
              const list = groups.get(d)!;
              const all = list.filter((v) => v.status !== "processing").every((v) => picked.has(v.id));
              return (
                <div key={d} className="day-group">
                  <label className="day-head">
                    <input type="checkbox" checked={all} onChange={(e) => toggleDay(list, e.target.checked)} aria-label={`${d} 영상 모두 선택`} />
                    <h4>{d}</h4><span className="sm muted">{list.length}개</span>
                  </label>
                  <table className="t">
                    <tbody>
                      {list.map((v) => (
                        <tr key={v.id}>
                          <td className="pick">
                            <input type="checkbox" checked={picked.has(v.id)} disabled={v.status === "processing"} onChange={() => toggle(v.id)}
                              aria-label={`${v.filename} 선택`} />
                          </td>
                          <td><Link href={`/videos/${v.id}`}>{v.filename}</Link></td>
                          <td className="num">{v.duration ? clock(v.duration) : "–"}</td>
                          <td>{STATUS[v.status]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              );
            })}
            {!jump && shown < dates.length && (
              <button type="button" className="btn ghost" onClick={() => setShown((n) => n + STEP)}>
                이전 {Math.min(STEP, dates.length - shown)}일 더 보기 ({dates.length - shown}일 남음)
              </button>
            )}
          </>
        )}
      </section>
      <ConfirmDelete open={asking} count={picked.size} busy={deleting} onCancel={() => setAsking(false)} onConfirm={remove} />
    </>
  );
}
