import type { z } from "zod";

export const API_BASE_PATH = "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ApiRequestInit = Omit<RequestInit, "body"> & { body?: unknown };

export async function apiFetch<TSchema extends z.ZodType>(
  path: `/${string}`,
  schema: TSchema,
  { body, headers, ...init }: ApiRequestInit = {},
): Promise<z.infer<TSchema>> {
  const response = await fetch(`${API_BASE_PATH}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(body !== undefined && { "Content-Type": "application/json" }),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  const payload: unknown = await response.json().catch(() => undefined);

  if (!response.ok) {
    throw new ApiError(
      `${init.method ?? "GET"} ${path} failed with ${response.status}`,
      response.status,
      payload,
    );
  }

  const parsed = schema.safeParse(payload);
  if (!parsed.success) {
    throw new ApiError(`Unexpected response shape from ${path}`, response.status, parsed.error);
  }
  return parsed.data;
}
