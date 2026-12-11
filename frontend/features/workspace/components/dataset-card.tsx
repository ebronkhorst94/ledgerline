import type { ReactNode } from "react";
import { Tooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/cn";
import type { DatasetTone } from "../types";

const dotClass: Record<DatasetTone, string> = {
  ready: "bg-teal",
  pending: "bg-line-strong",
  down: "bg-ink",
};

type DatasetCardProps = {
  title: string;
  tone: DatasetTone;
  children: ReactNode;
};

export function DatasetCard({ title, tone, children }: DatasetCardProps) {
  return (
    <Tooltip label={title} className="mt-auto" contentClassName="hidden md:collapsed:flex">
      <div
        className={cn(
          "flex w-full flex-col gap-2 overflow-hidden rounded-card border border-line bg-surface p-3",
          "md:collapsed:size-10 md:collapsed:items-center md:collapsed:justify-center md:collapsed:p-0",
        )}
      >
        <p className="flex items-center gap-2 text-nav font-semibold text-ink">
          <span aria-hidden className={cn("size-2 shrink-0 rounded-full", dotClass[tone])} />
          <span className="truncate md:collapsed:sr-only">{title}</span>
        </p>
        <p className="text-xs leading-normal text-muted md:collapsed:sr-only">{children}</p>
      </div>
    </Tooltip>
  );
}
