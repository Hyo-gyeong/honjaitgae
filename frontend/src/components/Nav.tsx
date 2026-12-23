"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { applyTheme, charSrc } from "@/lib/profile";

const LINKS = [
  { href: "/", label: "영상 분석" },
  { href: "/reports", label: "리포트" },
  { href: "/settings", label: "설정" },
  { href: "/admin", label: "관리자" },
];

export function Nav() {
  const path = usePathname();
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/videos") : path.startsWith(href));
  return (
    <aside className="side">
      <Link href="/" className="brand">
        <img className="light-only" src={charSrc("shiba", "smile")} alt="" />
        <img className="dark-only" src={charSrc("shiba", "smile", true)} alt="" />
        혼자있개
      </Link>
      {LINKS.map((l) => (
        <Link key={l.href} href={l.href} className="nav" aria-current={active(l.href) ? "page" : undefined}>
          {l.label}
        </Link>
      ))}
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
