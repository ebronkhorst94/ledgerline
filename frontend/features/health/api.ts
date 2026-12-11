import { z } from "zod";
import { apiFetch } from "@/lib/api/client";

export const healthSchema = z.object({
  status: z.literal("ok"),
});

export type Health = z.infer<typeof healthSchema>;

export function getHealth(signal?: AbortSignal): Promise<Health> {
  return apiFetch("/health", healthSchema, { signal });
}
