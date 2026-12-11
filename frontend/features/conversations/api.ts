import { z } from "zod";
import { ApiError, apiFetch } from "@/lib/api/client";
import { askResponseSchema } from "@/features/chat/ask-response";

/** Mirrors src/ledgerline/conversations/schema.py. */
export const conversationSummarySchema = z.object({
  conversation_id: z.string().uuid(),
  title: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type ConversationSummary = z.infer<typeof conversationSummarySchema>;

export const toolStepSchema = z.object({
  id: z.string(),
  name: z.string(),
  input: z.record(z.string(), z.unknown()).nullable(),
  is_error: z.boolean(),
  summary: z.string().nullable(),
  detail: z.string().nullable(),
  /** Absent on turns saved before tool timings were recorded. */
  duration_ms: z.number().int().nullish(),
});

export const conversationSchema = conversationSummarySchema.extend({
  turns: z.array(
    z.object({
      position: z.number().int(),
      question: z.string(),
      response: askResponseSchema,
      tools: z.array(toolStepSchema),
      created_at: z.string(),
    }),
  ),
});
export type Conversation = z.infer<typeof conversationSchema>;

export function listConversations(signal?: AbortSignal): Promise<ConversationSummary[]> {
  return apiFetch("/conversations", z.array(conversationSummarySchema), { signal });
}

/** Resolves to null when the API has no conversation with this id. */
export async function getConversation(id: string, signal?: AbortSignal): Promise<Conversation | null> {
  try {
    return await apiFetch(`/conversations/${encodeURIComponent(id)}`, conversationSchema, { signal });
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 422)) return null;
    throw error;
  }
}
