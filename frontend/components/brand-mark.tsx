import { cn } from "@/lib/cn";

/** ledgerline mark: three ledger lines converging on a teal node. Decorative. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 125 100" aria-hidden focusable="false" className={cn("shrink-0", className)}>
      <g className="fill-none stroke-ink" strokeWidth={8} strokeLinecap="round">
        <path d="M11 11H29C67 11 74 50 108 50" />
        <path d="M11 50H108" />
        <path d="M11 89H29C67 89 74 50 108 50" />
      </g>
      <g className="fill-ink">
        <circle cx="11" cy="11" r="11" />
        <circle cx="11" cy="50" r="11" />
        <circle cx="11" cy="89" r="11" />
      </g>
      <circle cx="108" cy="50" r="17" className="fill-teal" />
    </svg>
  );
}
