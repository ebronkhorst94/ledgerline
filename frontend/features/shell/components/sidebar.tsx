"use client";

import { useRef, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { cn } from "@/lib/cn";
import { useBodyScrollLock } from "@/lib/hooks/use-body-scroll-lock";
import { useFocusTrap } from "@/lib/hooks/use-focus-trap";
import { useSidebar } from "../sidebar-context";
import { SIDEBAR_ID } from "../sidebar-preference";

/**
 * One element, two behaviours: an in-flow column (or slim rail) from `md` up,
 * and a modal off-canvas drawer below it.
 */
export function Sidebar({ children }: { children: ReactNode }) {
  const { drawerOpen, closeDrawer } = useSidebar();
  const ref = useRef<HTMLElement>(null);
  const state = drawerOpen ? "open" : "closed";

  useFocusTrap(ref, drawerOpen);
  useBodyScrollLock(drawerOpen);

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (drawerOpen && event.key === "Escape") {
      event.stopPropagation();
      closeDrawer();
    }
  }

  function onClick(event: MouseEvent<HTMLElement>) {
    if (drawerOpen && event.target instanceof Element && event.target.closest("a[href]")) {
      closeDrawer();
    }
  }

  return (
    <>
      <div
        aria-hidden
        data-state={state}
        onClick={closeDrawer}
        className="pointer-events-none fixed inset-0 z-30 bg-ink/40 opacity-0 transition-opacity duration-200 data-[state=open]:pointer-events-auto data-[state=open]:opacity-100 md:hidden"
      />
      <aside
        ref={ref}
        id={SIDEBAR_ID}
        aria-label="Sidebar"
        role={drawerOpen ? "dialog" : undefined}
        aria-modal={drawerOpen || undefined}
        data-state={state}
        onKeyDown={onKeyDown}
        onClick={onClick}
        className={cn(
          "flex flex-col gap-5 border-r border-line bg-surface-subtle px-4 py-5",
          "invisible fixed inset-y-0 left-0 z-40 w-sidebar max-w-[85vw] -translate-x-full shadow-drawer",
          "transition-[translate,visibility] duration-200 ease-standard",
          "data-[state=open]:visible data-[state=open]:translate-x-0 data-[state=open]:transition-[translate]",
          "md:visible md:sticky md:top-0 md:z-20 md:h-dvh md:max-w-none md:shrink-0 md:translate-x-0 md:shadow-none",
          "md:transition-[width,padding] md:collapsed:w-rail md:collapsed:px-3",
        )}
      >
        {children}
      </aside>
    </>
  );
}
