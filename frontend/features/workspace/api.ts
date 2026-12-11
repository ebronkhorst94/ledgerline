import { z } from "zod";
import { ApiError, apiFetch } from "@/lib/api/client";

export const indexedDatasetSchema = z.object({
  name: z.string().nullable(),
  model_count: z.number().int().nullable(),
  glossary_term_count: z.number().int().nullable(),
  chunk_count: z.number().int().nullable(),
  manifest_hash: z.string().nullable(),
  indexed_at: z.string().nullable(),
});

export type IndexedDataset = z.infer<typeof indexedDatasetSchema>;

/** Resolves to null until the first ingest has finished (the API answers 404). */
export async function getIndexedDataset(signal?: AbortSignal): Promise<IndexedDataset | null> {
  try {
    return await apiFetch("/corpus/dataset", indexedDatasetSchema, { signal });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}
