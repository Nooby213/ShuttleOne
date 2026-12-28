"use client";

import { useState } from "react";

import { secondary } from "@/lib/ui";

export function CopyButton({ text, children }: { text: string; children: string }) {
  const [message, setMessage] = useState("");
  return (
    <span className="inline-flex flex-wrap items-center gap-3">
      <button
        type="button"
        className={secondary}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            setMessage("복사했어요.");
          } catch {
            setMessage("이 브라우저에서는 복사할 수 없어요.");
          }
        }}
      >
        {children}
      </button>
      <span role="status" className="empty:hidden">
        {message}
      </span>
    </span>
  );
}
