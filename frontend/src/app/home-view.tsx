"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AwayEditor } from "@/components/AwayEditor";
import { api, API_URL, clock, type Away, type VideoItem } from "@/lib/api";
import { callName, charSrc, loadProfile } from "@/lib/profile";

const STATUS = { processing: "분석 중", done: "완료", failed: "실패" };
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

  useEffect(() => {
    api<VideoItem[]>("/videos").then(setVideos).catch((e) => setError(e.message));
  }, []);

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
        <h3>지난 분석</h3>
        {videos === null ? <p className="muted">불러오는 중이에요.</p> : videos.length === 0 ? (
          <p className="muted">아직 분석한 영상이 없어요. 첫 영상을 올려 보세요.</p>
        ) : (
          <table className="t">
            <thead><tr><th>촬영한 날</th><th>파일</th><th className="num">길이</th><th>상태</th></tr></thead>
            <tbody>
              {videos.map((v) => (
                <tr key={v.id}>
                  <td>{v.recorded_on}</td>
                  <td><Link href={`/videos/${v.id}`}>{v.filename}</Link></td>
                  <td className="num">{v.duration ? clock(v.duration) : "–"}</td>
                  <td>{STATUS[v.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
