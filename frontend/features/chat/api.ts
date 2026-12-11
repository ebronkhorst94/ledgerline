import { z } from "zod";
import { API_BASE_PATH, ApiError } from "@/lib/api/client";
import { askResponseSchema } from "./ask-response";

/** Mirrors the SSE events of POST /ask (src/ledgerline/agent/events.py, routes/ask.py). */
export const streamEventSchema = z.discriminatedUnion("type", [
  z.object({
    type: z.literal("conversation"),
    conversation_id: z.string(),
    title: z.string(),
  }),
  z.object({ type: z.literal("step_started"), step: z.number().int() }),
  z.object({ type: z.literal("tool_started"), id: z.string(), name: z.string() }),
  z.object({
    type: z.literal("tool_called"),
    id: z.string(),
    name: z.string(),
    input: z.record(z.string(), z.unknown()),
  }),
  z.object({
    type: z.literal("tool_finished"),
    id: z.string(),
    name: z.string(),
    is_error: z.boolean(),
    summary: z.string(),
    detail: z.string(),
    duration_ms: z.number().int(),
  }),
  z.object({ type: z.literal("answer_delta"), text: z.string() }),
  z.object({ type: z.literal("answer_reset") }),
  z.object({ type: z.literal("done"), response: askResponseSchema }),
  z.object({ type: z.literal("failed"), status: z.number().int(), detail: z.string() }),
]);
export type StreamEvent = z.infer<typeof streamEventSchema>;

function parseFrame(frame: string): StreamEvent | null {
  const data = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart())
    .join("\n");
  if (!data) return null;
  const parsed = streamEventSchema.safeParse(JSON.parse(data));
  if (parsed.success) return parsed.data;
  // `done` must match the contract; other unknown events are skipped for forward compatibility.
  if (data.includes('"type":"done"')) {
    throw new ApiError("Unexpected response shape from /ask", 200, parsed.error);
  }
  return null;
}

export async function streamAnswer(
  question: string,
  conversationId: string,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE_PATH}/ask`, {
    method: "POST",
    headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId }),
    signal,
  });
  if (!response.ok || !response.body) {
    const payload: unknown = await response.json().catch(() => undefined);
    throw new ApiError(`POST /ask failed with ${response.status}`, response.status, payload);
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replaceAll("\r\n", "\n");
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const event = parseFrame(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);
      if (event) onEvent(event);
    }
  }
}
