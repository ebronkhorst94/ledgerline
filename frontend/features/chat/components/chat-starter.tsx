"use client";

import { useState, type ReactNode } from "react";
import type { QuestionSubmission } from "../types";
import { Composer } from "./composer";

type ChatStarterProps = {
  onSubmit?: (submission: QuestionSubmission) => void;
  /** Rendered under the composer, e.g. suggestion cards. */
  children?: ReactNode;
};

function logSubmission(submission: QuestionSubmission) {
  if (process.env.NODE_ENV !== "production") console.info("[ledgerline] submit", submission);
}

export function ChatStarter({ onSubmit = logSubmission, children }: ChatStarterProps) {
  const [draft, setDraft] = useState("");

  function submit(question: string) {
    onSubmit({ question });
    setDraft("");
  }

  return (
    <>
      <Composer value={draft} onValueChange={setDraft} onSubmit={submit} />
      {children}
    </>
  );
}
