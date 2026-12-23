import type { Metadata } from "next";
import { Gowun_Dodum, Jua } from "next/font/google";
import { Suspense } from "react";
import { InlineScript } from "@/components/InlineScript";
import { Nav } from "@/components/Nav";
import "./globals.css";

// 한글 글꼴은 글자 수가 많아 미리 불러오지 않는다
const title = Jua({ weight: "400", variable: "--font-title", preload: false });
const body = Gowun_Dodum({ weight: "400", variable: "--font-body", preload: false });

export const metadata: Metadata = {
  title: "혼자있개",
  description: "집에 혼자 있던 반려견의 영상을 행동 기록과 하루 요약으로 바꿔 드려요.",
};

// 첫 화면을 그리기 전에 저장된 테마(없으면 기기 설정)를 적용해 깜빡임을 막는다
const THEME = `try{var t=localStorage.getItem("honja-theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" data-theme="light" className={`${title.variable} ${body.variable}`} suppressHydrationWarning>
      <body>
        <InlineScript html={THEME} />
        <div className="shell">
          <Suspense fallback={<aside className="side" />}>
            <Nav />
          </Suspense>
          <main className="main">{children}</main>
        </div>
      </body>
    </html>
  );
}
