"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useConversation } from "@/features/conversations/queries";
import { ask, hydrate, isBusy, setActiveSession, stop, useSession } from "../session-store";
import { Composer } from "./composer";
import { AssistantMessage, UserMessage } from "./messages";

const PINNED_SLACK_PX = 96;

/** Keeps the window scrolled to the bottom while content grows, unless the reader scrolled up. */
function useStickToBottom() {
  const contentRef = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);

  useEffect(() => {
    const el = contentRef.current;
    if (!el) return;
    const root = document.documentElement;
    const onScroll = () => {
      pinned.current = root.scrollHeight - (window.scrollY + window.innerHeight) < PINNED_SLACK_PX;
    };
    const observer = new ResizeObserver(() => {
      if (pinned.current) window.scrollTo({ top: root.scrollHeight });
    });
    observer.observe(el);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", onScroll);
    };
  }, []);

  function pin() {
    pinned.current = true;
  }

  return { contentRef, pin };
}

export function ChatThread({ id }: { id: string }) {
  const session = useSession(id);
  const [draft, setDraft] = useState("");
  const { contentRef, pin } = useStickToBottom();

  const saved = useConversation(id, !session);

  useEffect(() => {
    setActiveSession(id);
    return () => setActiveSession(null);
  }, [id]);

  useEffect(() => {
    if (saved.data) hydrate(saved.data);
  }, [saved.data]);

  if (!session) {
    if (saved.isPending || saved.data) {
      return (
        <p role="status" className="flex flex-1 items-center justify-center text-sm text-muted">
          Loading conversation…
        </p>
      );
    }
    return (
      <div className="mx-auto flex max-w-content flex-1 flex-col items-center justify-center gap-3 px-4 text-center">
        <h1 className="text-display-sm font-semibold">
          {saved.isError ? "Couldn’t load this conversation" : "This conversation doesn’t exist"}
        </h1>
        <p className="max-w-subcopy text-lead text-muted">
          {saved.isError
            ? "The API didn’t respond. Is the stack running (make up)?"
            : "It may have been started on another database, or the link is wrong."}
        </p>
        <Link href="/" className="text-sm font-medium">
          Ask a new question
        </Link>
      </div>
    );
  }

  const last = session.exchanges.at(-1);
  const busy = last ? isBusy(last.reply) : false;

  function submit(question: string) {
    pin();
    ask(id, question);
    setDraft("");
  }

  return (
    <div className="flex flex-1 flex-col">
      <h1 className="sr-only">{session.title}</h1>
      <div
        ref={contentRef}
        role="log"
        aria-label="Conversation"
        className="mx-auto flex w-full max-w-thread flex-1 flex-col gap-8 px-4 pt-4 pb-10 sm:px-6"
      >
        {session.exchanges.map((exchange) => (
          <div key={exchange.id} className="flex flex-col gap-6">
            <UserMessage text={exchange.question} />
            <AssistantMessage sessionId={id} exchange={exchange} />
          </div>
        ))}
      </div>
      <div className="sticky bottom-0 z-10 bg-linear-to-t from-surface from-70% to-transparent px-4 pt-6 pb-4 sm:px-6">
        <div className="mx-auto flex w-full max-w-thread flex-col gap-2">
          <Composer
            value={draft}
            onValueChange={setDraft}
            onSubmit={submit}
            busy={busy}
            onStop={last ? () => stop(last.id) : undefined}
            rows={1}
            autoFocus
            placeholder="Ask another question"
          />
          <p className="text-center text-xs text-muted">
            Follow-ups can use earlier answers in this conversation.
          </p>
        </div>
      </div>
    </div>
  );
}
