"use client";

import { useId, useState, type ComponentType } from "react";
import {
  AlertIcon,
  CheckIcon,
  ChevronRightIcon,
  DatabaseIcon,
  SearchIcon,
  SpinnerIcon,
  TableIcon,
  WrenchIcon,
  type IconProps,
} from "@/components/ui/icons";
import { cn } from "@/lib/cn";
import { formatDuration } from "../format";
import type { ToolStep } from "../session-store";

type ToolCopy = {
  icon: ComponentType<IconProps>;
  active: string;
  done: string;
  /** Short inline description of the call's input. */
  target: (input: Record<string, unknown>) => string | null;
};

const text = (value: unknown) => (typeof value === "string" && value.trim() ? value.trim() : null);

const tools: Record<string, ToolCopy> = {
  search_docs: {
    icon: SearchIcon,
    active: "Searching docs",
    done: "Searched docs",
    target: (input) => {
      const query = text(input.query);
      return query && `“${query}”`;
    },
  },
  get_model_schema: {
    icon: TableIcon,
    active: "Reading model",
    done: "Read model",
    target: (input) => text(input.model_name),
  },
  run_sql: {
    icon: DatabaseIcon,
    active: "Running SQL",
    done: "Ran SQL",
    target: (input) => text(input.sql)?.replace(/\s+/g, " ") ?? null,
  },
};

function copyFor(name: string): ToolCopy {
  return (
    tools[name] ?? {
      icon: WrenchIcon,
      active: `Calling ${name}`,
      done: `Called ${name}`,
      target: () => null,
    }
  );
}

function prettyDetail(detail: string): string {
  try {
    return JSON.stringify(JSON.parse(detail), null, 2);
  } catch {
    return detail;
  }
}

function StatusIcon({ status }: { status: ToolStep["status"] }) {
  if (status === "done") return <CheckIcon className="size-3.5 text-teal-deep" />;
  if (status === "error") return <AlertIcon className="size-3.5 text-danger" />;
  return <SpinnerIcon className="size-3.5 animate-spin text-muted" />;
}

export function ToolCall({ tool }: { tool: ToolStep }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const copy = copyFor(tool.name);
  const Icon = copy.icon;
  const finished = tool.status === "done" || tool.status === "error";
  const target = tool.input ? copy.target(tool.input) : null;
  const sql = tool.name === "run_sql" ? text(tool.input?.sql) : null;

  return (
    <li className="animate-rise">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={panelId}
        className="group flex w-full min-w-0 items-center gap-2 rounded-item px-2 py-1.5 text-left text-sm transition-colors duration-150 hover:bg-surface-muted"
      >
        <span className="grid size-6 shrink-0 place-items-center rounded-full border border-line bg-surface text-ink-soft">
          <Icon className="size-3.5" />
        </span>
        <span className={cn("shrink-0 font-medium", finished ? "text-ink-soft" : "text-shimmer")}>
          {finished ? copy.done : copy.active}
        </span>
        {target && <span className="min-w-0 truncate font-mono text-xs text-muted">{target}</span>}
        <span className="ml-auto flex shrink-0 items-center gap-1.5 pl-2 text-xs text-muted">
          {tool.summary && (
            <span className={cn("max-w-48 truncate", tool.status === "error" && "text-danger")}>
              {tool.summary}
            </span>
          )}
          {tool.durationMs !== null && (
            <>
              <span aria-hidden>·</span>
              <span className="tabular-nums" title="How long the tool took to run">
                {formatDuration(tool.durationMs)}
              </span>
            </>
          )}
          <StatusIcon status={tool.status} />
          <ChevronRightIcon
            className={cn("size-3.5 transition-transform duration-150", open && "rotate-90")}
          />
        </span>
      </button>
      {open && (
        <div id={panelId} className="mt-1 mb-2 ml-10 flex flex-col gap-2">
          {tool.input && (
            <section className="flex flex-col gap-1">
              <span className="text-xs font-medium text-muted">Input</span>
              <pre className="max-h-60 overflow-auto rounded-item bg-surface-muted p-3 font-mono text-xs whitespace-pre-wrap text-ink">
                {sql ?? JSON.stringify(tool.input, null, 2)}
              </pre>
            </section>
          )}
          <section className="flex flex-col gap-1">
            <span className="text-xs font-medium text-muted">Output</span>
            <pre className="max-h-60 overflow-auto rounded-item bg-surface-muted p-3 font-mono text-xs whitespace-pre-wrap text-ink">
              {tool.detail ? prettyDetail(tool.detail) : "Waiting for the tool to finish…"}
            </pre>
          </section>
        </div>
      )}
    </li>
  );
}
