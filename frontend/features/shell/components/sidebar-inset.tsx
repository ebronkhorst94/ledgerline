"use client";

import type { ReactNode } from "react";
import { useSidebar } from "../sidebar-context";

/** Everything beside the sidebar; inert while the mobile drawer is open. */
export function SidebarInset({ children }: { children: ReactNode }) {
  const { drawerOpen } = useSidebar();
  return (
    <div inert={drawerOpen} className="flex min-w-0 flex-1 flex-col">
      {children}
    </div>
  );
}
