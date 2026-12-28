"use client";

import { useEffect, useRef } from "react";

/** 기록 삭제 전 한 번 더 묻는 창. 되돌릴 수 없고 리포트가 바뀐다는 점을 알린다 */
export function ConfirmDelete({ open, count, busy, onCancel, onConfirm }: {
  open: boolean; count: number; busy: boolean; onCancel: () => void; onConfirm: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} className="confirm" onCancel={(e) => { e.preventDefault(); if (!busy) onCancel(); }} aria-labelledby="confirm-title">
      <h2 id="confirm-title">영상 기록 {count}개를 삭제할까요?</h2>
      <ul>
        <li>삭제한 기록은 되돌릴 수 없어요.</li>
        <li>이 기록이 들어간 하루·주간·평균 리포트와 날짜 비교, 특이점 요약 결과가 바뀔 수 있어요.</li>
        <li>장면마다 고친 판정과 이탈 구간도 함께 지워져요.</li>
      </ul>
      <div className="row">
        <button type="button" className="btn ghost" disabled={busy} onClick={onCancel}>취소</button>
        <button type="button" className="btn danger" disabled={busy} onClick={onConfirm} autoFocus={false}>
          {busy ? "삭제하는 중" : `기록 ${count}개 삭제`}
        </button>
      </div>
    </dialog>
  );
}
