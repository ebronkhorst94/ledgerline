import { queryOptions, useSuspenseQuery } from "@tanstack/react-query";
import { getIndexedDataset } from "./api";

export const workspaceKeys = {
  dataset: ["workspace", "dataset"] as const,
};

export const workspaceQueries = {
  dataset: () =>
    queryOptions({
      queryKey: workspaceKeys.dataset,
      queryFn: ({ signal }) => getIndexedDataset(signal),
      refetchInterval: 30_000,
    }),
};

export function useIndexedDataset() {
  return useSuspenseQuery(workspaceQueries.dataset());
}
