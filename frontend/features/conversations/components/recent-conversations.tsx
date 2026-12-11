"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { QueryBoundary } from "@/components/query-boundary";
import { useActiveSessionId } from "@/features/chat/session-store";
import { cn } from "@/lib/cn";
import { useConversations } from "../queries";

function Shell({ children }: { children: ReactNode }) {
  return (
    <nav aria-label="Recent questions" className="-mx-1 flex min-h-0 flex-1 flex-col md:collapsed:hidden">
      <h2 className="px-3 pb-1.5 text-xs font-medium text-muted">Recent</h2>
      {children}
    </nav>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="px-3 text-nav text-muted">{children}</p>;
}

function ConversationList() {
  const { data: conversations } = useConversations();
  const activeId = useActiveSessionId();

  if (conversations.length === 0) return <Note>Questions you ask will appear here.</Note>;

  return (
    <ul className="flex min-h-0 flex-col gap-0.5 overflow-y-auto px-1">
      {conversations.map((conversation) => {
        const current = conversation.conversation_id === activeId;
        return (
          <li key={conversation.conversation_id}>
            <Link
              href={`/chat/${conversation.conversation_id}`}
              title={conversation.title}
              aria-current={current ? "page" : undefined}
              className={cn(
                "block truncate rounded-item p-2 text-nav text-ink-soft transition-colors duration-150 hover:bg-surface-muted hover:text-ink focus-visible:-outline-offset-2",
                current && "bg-surface-muted font-medium text-ink",
              )}
            >
              {conversation.title}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function ListSkeleton() {
  return (
    <ul aria-hidden className="flex flex-col gap-2 px-3 pt-1">
      {[72, 88, 64].map((width) => (
        <li key={width} className="h-4 animate-pulse rounded-item bg-surface-muted" style={{ width: `${width}%` }} />
      ))}
    </ul>
  );
}

/** Saved conversations from the API, most recently active first. */
export function RecentConversations() {
  return (
    <Shell>
      <QueryBoundary loading={<ListSkeleton />} error={<Note>Couldn’t load recent questions.</Note>}>
        <ConversationList />
      </QueryBoundary>
    </Shell>
  );
}
