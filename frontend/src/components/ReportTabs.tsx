"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/reports", label: "기간 리포트" },
  { href: "/reports/average", label: "평균" },
  { href: "/reports/compare", label: "날짜 비교" },
];

/** 리포트 화면 위쪽 탭. 주소가 탭마다 다르다 */
export function ReportTabs() {
  const path = usePathname();
  return (
    <nav className="tabs" aria-label="리포트 종류">
      {TABS.map((t) => (
        <Link key={t.href} href={t.href} aria-current={path === t.href ? "page" : undefined}>{t.label}</Link>
      ))}
    </nav>
  );
}

/** 시뮬레이션 기록이 섞인 화면 맨 아래에 작게 붙는 안내 */
export function SimNote({ show }: { show: boolean }) {
  return show ? <p className="sim-note">이 화면에는 발표용 시뮬레이션 기록이 포함되어 있어요. 실제로 관찰한 기록이 아니에요.</p> : null;
}
