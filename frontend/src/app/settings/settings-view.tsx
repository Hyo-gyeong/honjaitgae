"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, clearToken, type Me } from "@/lib/api";
import { applyTheme, BREEDS, callName, charSrc, DEFAULT, loadProfile, saveProfile, type Profile, type Theme } from "@/lib/profile";

export function SettingsView() {
  const [p, setP] = useState<Profile>(loadProfile);
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem("honja-theme") as Theme) ?? "system");
  const update = (patch: Partial<Profile>) => {
    const next = { ...p, ...patch };
    setP(next);
    saveProfile({ ...next, name: next.name.trim() || DEFAULT.name });
  };
  const name = p.name.trim() || DEFAULT.name;

  return (
    <>
      <div>
        <h1>설정</h1>
        <p className="muted">모든 항목은 선택이에요. 바꾸면 바로 저장돼요.</p>
      </div>
      <div className="grid2">
        <section className="card">
          <h3>캐릭터</h3>
          <div className="breeds" role="group" aria-label="견종">
            {BREEDS.map((b) => (
              <button key={b.id} type="button" aria-pressed={p.breed === b.id} onClick={() => update({ breed: b.id })}>
                <img className="light-only" src={charSrc(b.id, "smile")} alt="" />
                <img className="dark-only" src={charSrc(b.id, "smile", true)} alt="" />
                {b.name}
              </button>
            ))}
          </div>
        </section>
        <section className="card" style={{ alignItems: "center", textAlign: "center" }}>
          <img className="light-only" src={charSrc(p.breed, "smile")} width={150} height={150} alt="" />
          <img className="dark-only" src={charSrc(p.breed, "smile", true)} width={150} height={150} alt="" />
          <label className="field" style={{ width: "100%", maxWidth: 260 }}>이름
            <input className="input" value={p.name} maxLength={12} placeholder={DEFAULT.name} onChange={(e) => update({ name: e.target.value })} />
          </label>
          <p className="title" style={{ fontSize: 22 }}>{callName(name)}, 오늘도 잘 지냈어?</p>
        </section>
      </div>
      <Account />
      <section className="card">
        <h3>화면</h3>
        <div className="seg" role="group" aria-label="테마">
          {([["system", "기기 설정"], ["light", "밝게"], ["dark", "어둡게"]] as [Theme, string][]).map(([t, l]) => (
            <button key={t} type="button" aria-pressed={theme === t} onClick={() => { setTheme(t); applyTheme(t); }}>{l}</button>
          ))}
        </div>
        <p className="sm muted">설정은 이 브라우저에만 저장돼요.</p>
      </section>
    </>
  );
}

const PROVIDER: Record<Me["provider"], string> = { local: "이메일", kakao: "카카오", naver: "네이버", google: "Google" };

function Account() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api<Me>("/auth/me").then(setMe).catch(() => setMe(null));
  }, []);

  const logout = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => null);
    clearToken();
    router.replace("/login");
  };

  const change = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api("/auth/password", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ current, new: next }),
      });
      setCurrent("");
      setNext("");
      setMsg({ ok: true, text: "비밀번호를 바꿨어요." });
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    }
  };

  return (
    <section className="card">
      <div className="head">
        <h3>계정</h3>
        <button type="button" className="btn ghost sm" onClick={logout}>로그아웃</button>
      </div>
      {me && <p>{PROVIDER[me.provider]} 계정{me.email ? ` · ${me.email}` : ""}</p>}
      {me?.provider === "local" && (
        <form className="row" onSubmit={change} style={{ alignItems: "flex-end" }}>
          <label className="field">현재 비밀번호
            <input className="input" type="password" autoComplete="current-password" required value={current}
              onChange={(e) => setCurrent(e.target.value)} />
          </label>
          <label className="field">새 비밀번호 (8자 이상)
            <input className="input" type="password" autoComplete="new-password" required minLength={8} value={next}
              onChange={(e) => setNext(e.target.value)} />
          </label>
          <button className="btn ghost">비밀번호 변경</button>
        </form>
      )}
      {msg && <p className={`banner ${msg.ok ? "info" : "bad"}`} role="status">{msg.text}</p>}
    </section>
  );
}
