import type { Answer, AskResponse, Column, QueryResult, RunUsage } from "./ask-response";
import type { ToolStep } from "./session-store";

type Cell = string | number | boolean | null;

const numberFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const smallNumberFormat = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 3 });
const integerFormat = new Intl.NumberFormat("en-US");
// Identifiers and years read wrongly with thousands separators ("2,024").
const UNGROUPED_NAME = /(^|_)(id|year)$/i;

export function formatCell(value: Cell, type: Column["type"], name = ""): string {
  if (value === null) return "–";
  if (typeof value === "number") {
    if (Number.isInteger(value) && UNGROUPED_NAME.test(name)) return String(value);
    if (value !== 0 && Math.abs(value) < 1) return smallNumberFormat.format(value);
    return numberFormat.format(value);
  }
  if (typeof value === "boolean") return value ? "true" : "false";
  if (type === "timestamp") return value.replace("T", " ");
  return value;
}

export function formatTokens(count: number): string {
  return integerFormat.format(count);
}

/** "HIGH", "MEDIUM", "LOW", or "UNAVAILABLE" when Jev could not judge the answer. */
export function formatConfidence(answer: Answer): string {
  return (answer.confidence ?? "unavailable").toUpperCase();
}

/** Hover text: where the confidence came from and Jev's score. */
export function confidenceDetail(answer: Answer): string {
  if (answer.confidence_score !== null) {
    return `Judged by Jev (TypeSafe): ${Math.round(answer.confidence_score * 100)}% probability that the answer correctly answers the question, checked against the queries the agent ran`;
  }
  if (answer.confidence !== null) return "The model's own rating, saved before Jev judged answers";
  return "Jev could not judge this answer";
}

export function formatCost(usage: RunUsage): string {
  return usage.cost_usd === null ? "unknown" : `$${usage.cost_usd.toFixed(4)}`;
}

/** "<1 ms", "142 ms", "1.4 s", "12 s". */
export function formatDuration(ms: number): string {
  if (ms < 1) return "<1 ms";
  if (ms < 1000) return `${Math.max(0, Math.round(ms))} ms`;
  const seconds = ms / 1000;
  return seconds < 10 ? `${seconds.toFixed(1)} s` : `${Math.round(seconds)} s`;
}

/** Multi-row results speak for themselves: the answer card shows the table, not the prose. */
export function isTabular(result: QueryResult | null | undefined): boolean {
  return result?.display === "table" || result?.display === "time_series" || result?.display === "category";
}

/**
 * Table only when this turn ran the query behind a multi-row result. A follow-up answered from
 * the conversation reuses an earlier result, and its text is the answer.
 */
export function showsTableOnly(response: AskResponse | null, tools: readonly ToolStep[]): boolean {
  if (!response?.sql || !isTabular(response.result)) return false;
  return tools.some((tool) => tool.name === "run_sql" && tool.status === "done" && tool.input?.sql === response.sql);
}
