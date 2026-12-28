"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ADMIN_EVENT, api, clearAdminToken, clearToken, getAdminToken } from "@/lib/api";
import { applyTheme, charSrc } from "@/lib/profile";

const LINKS = [
  { href: "/", label: "영상 분석" },
  { href: "/reports", label: "리포트" },
  { href: "/settings", label: "설정" },
];
const ADMIN_LINKS = [{ href: "/admin", label: "관리자" }];

// 관리자로 로그인한 탭인지. 서버 렌더링과 어긋나지 않게 화면이 뜬 뒤에 읽는다
function useIsAdmin() {
  const [admin, setAdmin] = useState(false);
  useEffect(() => {
    const read = () => setAdmin(Boolean(getAdminToken()));
    read();
    addEventListener(ADMIN_EVENT, read);
    return () => removeEventListener(ADMIN_EVENT, read);
  }, []);
  return admin;
}

export function Nav() {
  const path = usePathname();
  const router = useRouter();
  const admin = useIsAdmin();
  // 관리자는 관리자 세션을, 보호자는 보호자 세션을 끝낸다
  const logout = async () => {
    await api(admin ? "/admin/logout" : "/auth/logout", { method: "POST" }).catch(() => null);
    if (admin) clearAdminToken();
    else clearToken();
    router.replace("/login");
  };
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/videos") : path.startsWith(href));
  return (
    <aside className="side">
      <Link href="/" className="brand">
        <img className="light-only" src={charSrc("shiba", "smile")} alt="" />
        <img className="dark-only" src={charSrc("shiba", "smile", true)} alt="" />
        혼자있개
      </Link>
      {(admin ? ADMIN_LINKS : LINKS).map((l) => (
        <Link key={l.href} href={l.href} className="nav" aria-current={active(l.href) ? "page" : undefined}>
          {l.label}
        </Link>
      ))}
      {!path.startsWith("/login") && <button type="button" className="nav" onClick={logout}>로그아웃</button>}
      <div className="foot">
        <ThemeToggle />
      </div>
    </aside>
  );
}

function ThemeToggle() {
  const [, rerender] = useState(0);
  const toggle = () => {
    applyTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark");
    rerender((n) => n + 1);
  };
  return (
    <button type="button" className="btn ghost sm" onClick={toggle}>
      <span className="light-only">어둡게 보기</span>
      <span className="dark-only">밝게 보기</span>
    </button>
  );
}
