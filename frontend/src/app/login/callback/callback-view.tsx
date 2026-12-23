"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { setToken } from "@/lib/api";

// 소셜 로그인 후 분석 서버가 #token=... 또는 #error=... 를 붙여 이 화면으로 보낸다
export function CallbackView() {
  const router = useRouter();
  const [hash] = useState(() => new URLSearchParams(location.hash.slice(1)));
  const token = hash.get("token");

  useEffect(() => {
    history.replaceState(null, "", location.pathname); // 주소창에 토큰을 남기지 않는다
    if (token) {
      setToken(token);
      router.replace("/");
    }
  }, [token, router]);

  if (token) return <p className="muted">로그인하는 중이에요.</p>;
  return (
    <div className="login">
      <section className="card">
        <p className="banner bad" role="alert">{hash.get("error") ?? "로그인 정보를 받지 못했습니다."}</p>
        <Link className="btn" href="/login">로그인 화면으로</Link>
      </section>
    </div>
  );
}
