"use client";

// 서버 HTML에서만 실행되는 인라인 스크립트 (Next.js 안내의 권장 방식)
export function InlineScript({ html }: { html: string }) {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
