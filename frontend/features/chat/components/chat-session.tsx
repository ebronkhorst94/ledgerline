"use client";

import { useRouter } from "next/navigation";
import { startSession } from "../session-store";
import { ChatStarter } from "./chat-starter";
import { DatasetSuggestions } from "./dataset-suggestions";

/** First question, typed or picked from a card: opens a session, starts streaming, and moves to its chat view. */
export function ChatSession() {
  const router = useRouter();

  function open(question: string) {
    router.push(`/chat/${startSession(question)}`);
  }

  return (
    <ChatStarter onSubmit={({ question }) => open(question)}>
      <DatasetSuggestions onPick={(question) => open(question.prompt)} />
    </ChatStarter>
  );
}
