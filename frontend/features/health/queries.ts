import { queryOptions, useSuspenseQuery } from "@tanstack/react-query";
import { getHealth } from "./api";

export const healthKeys = {
  all: ["health"] as const,
};

export const healthQueries = {
  status: () =>
    queryOptions({
      queryKey: healthKeys.all,
      queryFn: ({ signal }) => getHealth(signal),
      refetchInterval: 30_000,
    }),
};

export function useHealth() {
  return useSuspenseQuery(healthQueries.status());
}
