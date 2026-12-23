"use client";

import { use, type ReactNode } from "react";
import { browser } from "react-dom";

// 분석 서버와 브라우저 저장소를 쓰는 화면은 브라우저에서만 그린다
export function BrowserOnly({ children }: { children: ReactNode }) {
  use(browser("분석 서버 응답과 브라우저 저장소에 따라 화면이 달라진다."));
  return <>{children}</>;
}

export function Loading() {
  return <p className="muted">불러오는 중이에요.</p>;
}
