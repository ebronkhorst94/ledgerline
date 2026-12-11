"use client";

import { useSyncExternalStore } from "react";
import type { Conversation } from "@/features/conversations/api";
import { conversationKeys } from "@/features/conversations/queries";
import { ApiError } from "@/lib/api/client";
import { getQueryClient } from "@/lib/query/query-client";
import type { AskResponse } from "./ask-response";
import { streamAnswer, type StreamEvent } from "./api";

export type ToolStep = {
  id: string;
  name: string;
  input: Record<string, unknown> | null;
  status: "preparing" | "running" | "done" | "error";
  summary: string | null;
  detail: string | null;
  durationMs: number | null;
};

export type ReplyStatus = "thinking" | "streaming" | "done" | "failed" | "stopped";

export type Reply = {
  status: ReplyStatus;
  tools: ToolStep[];
  text: string;
  response: AskResponse | null;
  error: string | null;
};

export type Exchange = {
  id: string;
  question: string;
  reply: Reply;
};

export type Session = {
  id: string;
  title: string;
  exchanges: Exchange[];
};

type Listener = () => void;

const sessions = new Map<string, Session>();
const controllers = new Map<string, AbortController>();
const listeners = new Set<Listener>();
let activeId: string | null = null;

function emit() {
  for (const listener of listeners) listener();
}

function refreshConversationList() {
  void getQueryClient().invalidateQueries({ queryKey: conversationKeys.list });
}

function subscribe(listener: Listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function newId(): string {
  return crypto.randomUUID();
}

function updateExchange(sessionId: string, exchangeId: string, change: (reply: Reply) => Reply) {
  const session = sessions.get(sessionId);
  if (!session) return;
  sessions.set(sessionId, {
    ...session,
    exchanges: session.exchanges.map((exchange) =>
      exchange.id === exchangeId ? { ...exchange, reply: change(exchange.reply) } : exchange,
    ),
  });
  emit();
}

function updateTool(reply: Reply, id: string, change: (tool: ToolStep) => ToolStep): Reply {
  return { ...reply, tools: reply.tools.map((tool) => (tool.id === id ? change(tool) : tool)) };
}

function ensureTool(reply: Reply, id: string, name: string): Reply {
  if (reply.tools.some((tool) => tool.id === id)) return reply;
  const tool: ToolStep = {
    id,
    name,
    input: null,
    status: "preparing",
    summary: null,
    detail: null,
    durationMs: null,
  };
  return { ...reply, tools: [...reply.tools, tool] };
}

function reduce(reply: Reply, event: StreamEvent): Reply {
  switch (event.type) {
    case "conversation":
      return reply;
    case "step_started":
      return reply.status === "streaming" ? reply : { ...reply, status: "thinking" };
    case "tool_started":
      return ensureTool(reply, event.id, event.name);
    case "tool_called":
      return updateTool(ensureTool(reply, event.id, event.name), event.id, (tool) => ({
        ...tool,
        input: event.input,
        status: "running",
      }));
    case "tool_finished":
      return updateTool(reply, event.id, (tool) => ({
        ...tool,
        status: event.is_error ? "error" : "done",
        summary: event.summary,
        detail: event.detail,
        durationMs: event.duration_ms,
      }));
    case "answer_delta":
      return { ...reply, status: "streaming", text: reply.text + event.text };
    case "answer_reset":
      return { ...reply, status: "thinking", text: "" };
    case "done":
      return {
        ...reply,
        status: "done",
        response: event.response,
        text: event.response.answer?.text ?? reply.text,
      };
    case "failed":
      return { ...reply, status: "failed", error: describeFailure(event.status, event.detail) };
  }
}

function describeFailure(status: number, detail?: unknown): string {
  if (status === 422) return "The question was empty or too long (2,000 characters at most).";
  if (status === 503 && detail === "safety check unavailable") {
    return "The safety check (Jev) is unavailable, so questions can't be answered right now. Try again shortly.";
  }
  if (status === 503) return "The database is unavailable. Is the stack running (make up)?";
  return `The API returned ${status}.`;
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.message.startsWith("Unexpected response shape")) {
      return "The API returned an answer the UI doesn't recognise. Run make schema and rebuild the web app.";
    }
    const detail = (error.body as { detail?: unknown } | undefined)?.detail;
    return describeFailure(error.status, detail);
  }
  return "Could not reach the API.";
}

async function run(sessionId: string, exchangeId: string, question: string) {
  const controller = new AbortController();
  controllers.set(exchangeId, controller);
  let finished = false;
  try {
    await streamAnswer(
      question,
      sessionId,
      (event) => {
        if (event.type === "done" || event.type === "failed") finished = true;
        if (event.type === "conversation" || event.type === "done") refreshConversationList();
        updateExchange(sessionId, exchangeId, (reply) => reduce(reply, event));
      },
      controller.signal,
    );
    if (!finished) {
      updateExchange(sessionId, exchangeId, (reply) => ({
        ...reply,
        status: "failed",
        error: "The connection closed before the answer finished.",
      }));
    }
  } catch (error) {
    const stopped = controller.signal.aborted;
    updateExchange(sessionId, exchangeId, (reply) => ({
      ...reply,
      status: stopped ? "stopped" : "failed",
      error: stopped ? null : describeError(error),
    }));
  } finally {
    controllers.delete(exchangeId);
  }
}

function freshReply(): Reply {
  return { status: "thinking", tools: [], text: "", response: null, error: null };
}

function titleFor(question: string): string {
  const line = question.split("\n")[0]!.trim();
  return line.length > 60 ? `${line.slice(0, 57)}…` : line;
}

/** Creates a session, starts streaming its first answer, and returns the session id. */
export function startSession(question: string): string {
  const id = newId();
  sessions.set(id, { id, title: titleFor(question), exchanges: [] });
  ask(id, question);
  return id;
}

export function ask(sessionId: string, question: string) {
  const session = sessions.get(sessionId);
  if (!session) return;
  const exchange: Exchange = { id: newId(), question, reply: freshReply() };
  sessions.set(sessionId, { ...session, exchanges: [...session.exchanges, exchange] });
  emit();
  void run(sessionId, exchange.id, question);
}

/** Loads a saved conversation into the store, unless this tab already holds it. */
export function hydrate(conversation: Conversation) {
  const id = conversation.conversation_id;
  if (sessions.has(id)) return;
  sessions.set(id, {
    id,
    title: conversation.title,
    exchanges: conversation.turns.map((turn) => ({
      id: turn.response.run_id,
      question: turn.question,
      reply: {
        status: "done",
        tools: turn.tools.map((tool) => ({
          id: tool.id,
          name: tool.name,
          input: tool.input,
          status: tool.is_error ? "error" : "done",
          summary: tool.summary,
          detail: tool.detail,
          durationMs: tool.duration_ms ?? null,
        })),
        text: turn.response.answer?.text ?? "",
        response: turn.response,
        error: null,
      },
    })),
  });
  emit();
}

export function retry(sessionId: string, exchangeId: string) {
  const exchange = sessions.get(sessionId)?.exchanges.find((e) => e.id === exchangeId);
  if (!exchange) return;
  updateExchange(sessionId, exchangeId, freshReply);
  void run(sessionId, exchangeId, exchange.question);
}

export function stop(exchangeId: string) {
  controllers.get(exchangeId)?.abort();
}

export function isBusy(reply: Reply): boolean {
  return reply.status === "thinking" || reply.status === "streaming";
}

export function useSession(id: string): Session | undefined {
  return useSyncExternalStore(
    subscribe,
    () => sessions.get(id),
    () => undefined,
  );
}

/** The session whose thread is on screen; read from the store so the shell needs no route hooks. */
export function setActiveSession(id: string | null) {
  if (activeId === id) return;
  activeId = id;
  emit();
}

export function useActiveSessionId(): string | null {
  return useSyncExternalStore(
    subscribe,
    () => activeId,
    () => null,
  );
}
