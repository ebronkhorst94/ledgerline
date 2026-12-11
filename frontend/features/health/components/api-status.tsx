"use client";

import type { ReactNode } from "react";
import { useHealth } from "../queries";

export function ApiStatus() {
  const { data } = useHealth();
  return <StatusPill tone="ok">API {data.status}</StatusPill>;
}

export function ApiStatusFallback() {
  return <StatusPill tone="pending">Checking API…</StatusPill>;
}

export function ApiStatusError() {
  return <StatusPill tone="down">API unreachable</StatusPill>;
}

type Tone = "ok" | "pending" | "down";

const dotClass: Record<Tone, string> = {
  ok: "bg-teal",
  pending: "bg-line-strong",
  down: "bg-ink",
};

function StatusPill({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 rounded-card border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink-soft">
      <span aria-hidden className={`size-2 rounded-full ${dotClass[tone]}`} />
      {children}
    </span>
  );
}
