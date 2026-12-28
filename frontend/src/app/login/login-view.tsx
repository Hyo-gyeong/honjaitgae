"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, API_URL, setAdminToken, setToken } from "@/lib/api";
import { charSrc } from "@/lib/profile";

const SOCIAL: Record<string, string> = { kakao: "카카오 로그인", naver: "네이버 로그인", google: "Google 계정으로 로그인" };

export function LoginView() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [providers, setProviders] = useState<string[]>([]);
  // 관리자 로그인은 보호자 로그인과 따로 둔다. 관리자 세션이 끝나면 ?admin=1로 이 화면이 바로 열린다
  const [admin, setAdmin] = useState(() => new URLSearchParams(location.search).has("admin"));
  const [username, setUsername] = useState("");

  useEffect(() => {
    api<string[]>("/auth/providers").then(setProviders).catch(() => setProviders([]));
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api<{ token: string }>(`/auth/${mode}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }),
      });
      setToken(r.token);
      router.replace("/");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const adminSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api<{ token: string }>("/admin/login", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, password }),
      });
      setAdminToken(r.token);
      router.replace("/admin");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };
  const switchTo = (next: boolean) => { setAdmin(next); setError(""); setPassword(""); };

  if (admin) return (
    <div className="login">
      <section className="card">
        <div className="login-head">
          <img className="light-only" src={charSrc("shiba", "smile")} width={84} height={84} alt="" />
          <img className="dark-only" src={charSrc("shiba", "smile", true)} width={84} height={84} alt="" />
          <h1>관리자 로그인</h1>
          <p className="muted">보호자들의 수정 보고 집계를 보는 관리자 전용 로그인이에요.</p>
        </div>
        <form className="login-form" onSubmit={adminSubmit}>
          <label className="field">아이디
            <input className="input" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="field">비밀번호
            <input className="input" type="password" autoComplete="current-password" required value={password}
              onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <p className="banner bad" role="alert">{error}</p>}
          <button className="btn" disabled={busy}>관리자로 로그인</button>
        </form>
        <button type="button" className="btn ghost sm" onClick={() => switchTo(false)}>보호자 로그인으로 돌아가기</button>
      </section>
    </div>
  );

  return (
    <div className="login">
      <section className="card">
        <div className="login-head">
          <img className="light-only" src={charSrc("shiba", "smile")} width={84} height={84} alt="" />
          <img className="dark-only" src={charSrc("shiba", "smile", true)} width={84} height={84} alt="" />
          <h1>혼자있개</h1>
          <p className="muted">혼자 있는 시간의 기록을 보려면 로그인하세요.</p>
        </div>
        <div className="seg" role="group" aria-label="로그인 또는 회원가입">
          <button type="button" aria-pressed={mode === "login"} onClick={() => setMode("login")}>로그인</button>
          <button type="button" aria-pressed={mode === "signup"} onClick={() => setMode("signup")}>회원가입</button>
        </div>
        <form className="login-form" onSubmit={submit}>
          <label className="field">이메일
            <input className="input" type="email" autoComplete="email" required value={email}
              onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="field">비밀번호{mode === "signup" && " (8자 이상)"}
            <input className="input" type="password" required minLength={mode === "signup" ? 8 : undefined}
              autoComplete={mode === "signup" ? "new-password" : "current-password"} value={password}
              onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <p className="banner bad" role="alert">{error}</p>}
          <button className="btn" disabled={busy}>{mode === "login" ? "로그인" : "가입하고 시작하기"}</button>
        </form>
        {providers.length > 0 && (
          <div className="social">
            <p className="sm muted">또는 다른 계정으로</p>
            {providers.map((p) => (
              <a key={p} className={`btn social-${p}`} href={`${API_URL}/auth/${p}/start`}>{SOCIAL[p] ?? p}</a>
            ))}
          </div>
        )}
        <div className="admin-entry">
          <span className="sm muted">서비스 관리자인가요?</span>
          <button type="button" className="btn ghost sm" onClick={() => switchTo(true)}>관리자 로그인</button>
        </div>
      </section>
    </div>
  );
}
