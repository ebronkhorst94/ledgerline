import { queryOptions, useQuery, useSuspenseQuery } from "@tanstack/react-query";
import { getConversation, listConversations } from "./api";

export const conversationKeys = {
  all: ["conversations"] as const,
  list: ["conversations", "list"] as const,
  detail: (id: string) => ["conversations", "detail", id] as const,
};

export const conversationQueries = {
  list: () =>
    queryOptions({
      queryKey: conversationKeys.list,
      queryFn: ({ signal }) => listConversations(signal),
    }),
  detail: (id: string) =>
    queryOptions({
      queryKey: conversationKeys.detail(id),
      queryFn: ({ signal }) => getConversation(id, signal),
      staleTime: Infinity,
    }),
};

export function useConversations() {
  return useSuspenseQuery(conversationQueries.list());
}

export function useConversation(id: string, enabled: boolean) {
  return useQuery({ ...conversationQueries.detail(id), enabled });
}
