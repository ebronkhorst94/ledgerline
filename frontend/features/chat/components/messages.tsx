"use client";

import { useEffect, useState } from "react";
import { BrandMark } from "@/components/brand-mark";
import { AlertIcon } from "@/components/ui/icons";
import { showsTableOnly } from "../format";
import { retry, type Exchange } from "../session-store";
import { AnswerDetails } from "./answer-details";
import { ToolCall } from "./tool-call";

export function UserMessage({ text }: { text: string }) {
  return (
    <div className="flex animate-rise justify-end">
      <p className="max-w-[85%] rounded-bubble rounded-br-md bg-ink px-4 py-2.5 text-lead whitespace-pre-wrap text-white sm:max-w-[75%]">
        {text}
      </p>
    </div>
  );
}

function ThinkingIndicator({ label }: { label: string }) {
  return (
    <div role="status" className="flex items-center gap-2 px-2 py-1.5 text-sm">
      <span aria-hidden className="flex gap-1">
        {[0, 150, 300].map((delay) => (
          <span
            key={delay}
            className="size-1.5 animate-dot rounded-full bg-teal-deep"
            style={{ animationDelay: `${delay}ms` }}
          />
        ))}
      </span>
      <span className="text-shimmer font-medium">{label}</span>
    </div>
  );
}

/**
 * Reveals streamed text a few characters per frame. The model often sends the answer in a handful
 * of large deltas; pacing them reads as typing. Speeds up as the backlog grows.
 */
function useSmoothText(target: string, animate: boolean): { text: string; revealing: boolean } {
  const [shown, setShown] = useState(animate ? 0 : target.length);
  const [base, setBase] = useState(target);
  if (!target.startsWith(base.slice(0, shown))) {
    setBase(target);
    setShown(0);
  } else if (base !== target) {
    setBase(target);
  }
  const visible = Math.min(shown, target.length);

  useEffect(() => {
    if (visible >= target.length) return;
    const frame = requestAnimationFrame(() => {
      setShown((n) => Math.min(target.length, n + Math.max(2, Math.ceil((target.length - n) / 24))));
    });
    return () => cancelAnimationFrame(frame);
  }, [visible, target.length]);

  return { text: target.slice(0, visible), revealing: visible < target.length };
}

export function AssistantMessage({ sessionId, exchange }: { sessionId: string; exchange: Exchange }) {
  const { reply } = exchange;
  const busy = reply.status === "thinking" || reply.status === "streaming";
  const toolRunning = reply.tools.some((tool) => tool.status === "preparing" || tool.status === "running");
  const showThinking = reply.status === "thinking" && !toolRunning;
  const [animate] = useState(busy);
  const smooth = useSmoothText(reply.text, animate);
  const tableOnly = reply.status === "done" && showsTableOnly(reply.response, reply.tools);

  return (
    <div className="flex animate-rise gap-3" aria-busy={busy}>
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full border border-line bg-surface">
        <BrandMark className="h-3.5 w-4.5" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <span className="sr-only">ledgerline said:</span>
        {reply.tools.length > 0 && (
          <ul aria-label="Agent steps" className="-mx-2 flex flex-col">
            {reply.tools.map((tool) => (
              <ToolCall key={tool.id} tool={tool} />
            ))}
          </ul>
        )}

        {showThinking && (
          <div className="-mx-2">
            <ThinkingIndicator label={reply.tools.length ? "Thinking about the results" : "Thinking"} />
          </div>
        )}

        {smooth.text && !tableOnly && (
          <p className="text-lead whitespace-pre-wrap text-ink">
            {smooth.text}
            {(reply.status === "streaming" || smooth.revealing) && (
              <span
                aria-hidden
                className="ml-0.5 inline-block h-[1.1em] w-0.5 translate-y-[0.2em] animate-caret bg-teal-deep"
              />
            )}
          </p>
        )}

        {reply.status === "done" && reply.response && (tableOnly || !smooth.revealing) && (
          <AnswerDetails response={reply.response} tableOnly={tableOnly} />
        )}

        {reply.status === "stopped" && <p className="text-sm text-muted">Stopped.</p>}

        {reply.status === "failed" && (
          <div
            role="alert"
            className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-item border border-line-strong bg-surface-subtle px-3 py-2 text-sm text-ink"
          >
            <AlertIcon className="size-4 text-danger" />
            <span>{reply.error}</span>
            <button
              type="button"
              onClick={() => retry(sessionId, exchange.id)}
              className="font-medium text-teal-deep hover:underline"
            >
              Try again
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
