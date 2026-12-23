"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { getToken } from "@/lib/api";
import { Loading } from "./BrowserOnly";

// 로그인 토큰이 없으면 로그인 화면으로 보낸다. 토큰이 만료된 경우는 api()가 401을 받고 처리한다.
export function RequireLogin({ children }: { children: ReactNode }) {
  const router = useRouter();
  const ok = Boolean(getToken());
  useEffect(() => {
    if (!ok) router.replace("/login");
  }, [ok, router]);
  return ok ? <>{children}</> : <Loading />;
}
