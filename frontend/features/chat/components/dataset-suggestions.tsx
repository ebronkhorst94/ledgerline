"use client";

import { QueryBoundary } from "@/components/query-boundary";
import { useIndexedDataset } from "@/features/workspace/queries";
import { suggestedQuestionsFor } from "../fixtures";
import type { SuggestedQuestion } from "../types";
import { SuggestedQuestions } from "./suggested-questions";

type DatasetSuggestionsProps = {
  onPick: (question: SuggestedQuestion) => void;
};

/** Suggestion cards for the indexed dataset; none until it loads, or when the project has no curated set. */
export function DatasetSuggestions({ onPick }: DatasetSuggestionsProps) {
  return (
    <QueryBoundary loading={null} error={null}>
      <IndexedDatasetSuggestions onPick={onPick} />
    </QueryBoundary>
  );
}

function IndexedDatasetSuggestions({ onPick }: DatasetSuggestionsProps) {
  const { data } = useIndexedDataset();
  const questions = suggestedQuestionsFor(data?.name ?? null);
  if (questions.length === 0) return null;
  return <SuggestedQuestions questions={questions} onPick={onPick} />;
}
