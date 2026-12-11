"use client";

import { useState } from "react";
import { buttonStyles } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { cn } from "@/lib/cn";
import type { AskResponse } from "../ask-response";
import { confidenceDetail, formatConfidence, formatCost, formatTokens } from "../format";
import { traceUrl } from "../trace-link";
import { ResultView } from "./result-view";

const stopMessages: Record<AskResponse["stop_reason"], string | null> = {
  final_answer: null,
  refused: null,
  budget_steps: "The agent ran out of steps before it could answer.",
  budget_tokens: "The agent ran out of its token budget before it could answer.",
  budget_time: "The agent ran out of time before it could answer.",
  error: "The agent could not answer.",
};

type Panel = "assumptions" | "sql" | "lineage" | null;

const panelButton = cn(
  buttonStyles({ variant: "ghost" }),
  "disabled:opacity-50 disabled:hover:bg-transparent disabled:hover:text-muted",
);

/** Everything after the answer text: stop notice, result, then modals for assumptions, SQL, lineage; trace link; usage. */
/** tableOnly: the answer text was hidden above the table, so the Assumptions modal carries it. */
export function AnswerDetails({ response, tableOnly }: { response: AskResponse; tableOnly: boolean }) {
  const [panel, setPanel] = useState<Panel>(null);
  const { answer, result, usage } = response;
  const stopMessage = stopMessages[response.stop_reason];

  if (response.stop_reason === "refused") return null;

  const summary = tableOnly ? answer?.text : undefined;
  const hasAssumptions = Boolean(summary || answer?.assumptions.length);
  const close = () => setPanel(null);

  return (
    <div className="flex animate-rise flex-col gap-4">
      {stopMessage && (
        <div
          role={response.stop_reason === "error" ? "alert" : "status"}
          className="rounded-item border border-line-strong bg-surface-subtle px-3 py-2 text-sm text-ink"
        >
          {stopMessage}
          {response.error && <span className="block font-mono text-xs text-muted">{response.error}</span>}
        </div>
      )}

      {!answer && !stopMessage && <p className="text-sm text-muted">No answer was returned.</p>}

      {result && <ResultView result={result} />}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setPanel("assumptions")}
          disabled={!hasAssumptions}
          aria-haspopup="dialog"
          className={panelButton}
        >
          Assumptions{answer && answer.assumptions.length > 0 ? ` (${answer.assumptions.length})` : ""}
        </button>
        <button
          type="button"
          onClick={() => setPanel("sql")}
          disabled={!response.sql}
          aria-haspopup="dialog"
          className={panelButton}
        >
          View SQL
        </button>
        <button
          type="button"
          onClick={() => setPanel("lineage")}
          disabled={response.models.length === 0}
          aria-haspopup="dialog"
          className={panelButton}
        >
          Lineage
        </button>
        {response.trace_id ? (
          <a
            href={traceUrl(response.trace_id)}
            target="_blank"
            rel="noopener noreferrer"
            title="Open this run's trace in Grafana: guard, each LLM step, tools, judge, cost and timing"
            className={panelButton}
          >
            View Trace
          </a>
        ) : (
          <button type="button" disabled title="No trace was recorded for this run" className={panelButton}>
            View Trace
          </button>
        )}
      </div>

      <Modal open={panel === "assumptions"} onClose={close} title="Assumptions">
        <div className="flex flex-col gap-4 text-sm">
          {summary && (
            <section className="flex flex-col gap-1">
              <h3 className="text-xs font-medium text-muted">Answer</h3>
              <p className="whitespace-pre-wrap text-ink">{summary}</p>
            </section>
          )}
          <section className="flex flex-col gap-1">
            {summary && <h3 className="text-xs font-medium text-muted">Assumptions</h3>}
            {answer && answer.assumptions.length > 0 ? (
              <ul className="list-disc pl-5 text-ink-soft">
                {answer.assumptions.map((assumption) => (
                  <li key={assumption}>{assumption}</li>
                ))}
              </ul>
            ) : (
              <p className="text-muted">The agent made no assumptions.</p>
            )}
          </section>
        </div>
      </Modal>
      <Modal open={panel === "sql"} onClose={close} title="SQL">
        <pre className="overflow-x-auto rounded-item bg-surface-muted p-3 font-mono text-xs whitespace-pre-wrap text-ink">
          {response.sql}
        </pre>
      </Modal>
      <Modal open={panel === "lineage"} onClose={close} title="Lineage">
        <p className="mb-2 text-xs text-muted">Models this query read (full lineage view coming soon):</p>
        <ul className="flex flex-wrap gap-2 font-mono text-xs">
          {response.models.map((model) => (
            <li key={model} className="rounded-item border border-line bg-surface px-2 py-1">
              {model}
            </li>
          ))}
        </ul>
      </Modal>

      <footer className="flex flex-wrap gap-x-4 gap-y-1 border-t border-line pt-3 text-xs text-muted tabular-nums">
        {answer && (
          <span title={confidenceDetail(answer)}>Confidence: {formatConfidence(answer)}</span>
        )}
        <span>{formatTokens(usage.input_tokens)} tokens in</span>
        <span>{formatTokens(usage.output_tokens)} tokens out</span>
        <span>Cost {formatCost(usage)}</span>
        <span>
          {usage.steps} {usage.steps === 1 ? "step" : "steps"}
        </span>
      </footer>
    </div>
  );
}
