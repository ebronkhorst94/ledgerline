import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type TooltipSide = "right" | "bottom";

type TooltipProps = {
  label: ReactNode;
  children: ReactNode;
  side?: TooltipSide;
  className?: string;
  /** Extra classes for the bubble, e.g. to show it only in certain layouts. */
  contentClassName?: string;
};

const sideClasses: Record<TooltipSide, string> = {
  right: "left-full top-1/2 ml-2 -translate-y-1/2",
  bottom: "top-full left-1/2 mt-2 -translate-x-1/2",
};

/**
 * Visual-only hint on hover or keyboard focus. The trigger must carry its own
 * accessible name, so the bubble is hidden from assistive tech.
 */
export function Tooltip({ label, children, side = "right", className, contentClassName }: TooltipProps) {
  return (
    <span className={cn("group/tooltip relative flex", className)}>
      {children}
      <span
        aria-hidden
        className={cn(
          "pointer-events-none absolute z-50 flex items-center gap-1.5 whitespace-nowrap rounded-item bg-ink px-2 py-1 text-xs font-medium text-white opacity-0 shadow-tooltip transition-opacity duration-150",
          "group-hover/tooltip:opacity-100 group-has-[:focus-visible]/tooltip:opacity-100",
          sideClasses[side],
          contentClassName,
        )}
      >
        {label}
      </span>
    </span>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded-[4px] bg-white/15 px-1 font-sans text-[11px] leading-4 text-white">
      {children}
    </kbd>
  );
}
