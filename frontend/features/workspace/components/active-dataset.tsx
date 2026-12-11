"use client";

import { QueryBoundary } from "@/components/query-boundary";
import { useIndexedDataset } from "../queries";
import { DatasetCard } from "./dataset-card";

const MANIFEST_ID_LENGTH = 6;

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

export function ActiveDataset() {
  return (
    <QueryBoundary
      loading={<DatasetCard title="Loading dataset…" tone="pending">Reading the corpus index</DatasetCard>}
      error={<DatasetCard title="Dataset unavailable" tone="down">Couldn’t reach the corpus index</DatasetCard>}
    >
      <IndexedDatasetCard />
    </QueryBoundary>
  );
}

function IndexedDatasetCard() {
  const { data } = useIndexedDataset();

  if (!data) {
    return (
      <DatasetCard title="No dataset yet" tone="pending">
        Run <span className="font-mono">make up</span> to index the dbt project
      </DatasetCard>
    );
  }

  const title = data.name ?? "dbt project";
  const manifestId = data.manifest_hash?.slice(0, MANIFEST_ID_LENGTH);

  if (!data.model_count || !data.glossary_term_count) {
    return (
      <DatasetCard title={title} tone="ready">
        Counts missing from this index: run <span className="font-mono">make reindex</span>
      </DatasetCard>
    );
  }

  return (
    <DatasetCard title={title} tone="ready">
      {plural(data.model_count, "model")} · glossary: {plural(data.glossary_term_count, "term")}
      {manifestId && (
        <>
          <br />
          Indexed from manifest <span className="font-mono">{manifestId}</span>
        </>
      )}
    </DatasetCard>
  );
}
