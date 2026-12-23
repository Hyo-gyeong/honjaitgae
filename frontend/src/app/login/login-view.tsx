"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, API_URL, setToken } from "@/lib/api";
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
      </section>
    </div>
  );
}
