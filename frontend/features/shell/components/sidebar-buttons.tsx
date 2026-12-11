"use client";

import { IconButton } from "@/components/ui/icon-button";
import { CloseIcon, MenuIcon, PanelLeftIcon } from "@/components/ui/icons";
import { Kbd, Tooltip } from "@/components/ui/tooltip";
import { useIsMac } from "@/lib/hooks/use-is-mac";
import { useSidebar } from "../sidebar-context";
import { SIDEBAR_ID } from "../sidebar-preference";

const SHORTCUT_ARIA = "Control+B Meta+B";

/** Desktop: collapses the sidebar to a rail and back. */
export function SidebarCollapseToggle({ className }: { className?: string }) {
  const { collapsed, toggleCollapsed } = useSidebar();
  const isMac = useIsMac();
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";

  return (
    <Tooltip
      className={className}
      label={
        <>
          {label}
          <Kbd>{isMac ? "⌘B" : "Ctrl+B"}</Kbd>
        </>
      }
    >
      <IconButton
        label={label}
        aria-expanded={!collapsed}
        aria-controls={SIDEBAR_ID}
        aria-keyshortcuts={SHORTCUT_ARIA}
        onClick={toggleCollapsed}
      >
        <PanelLeftIcon className="size-4.5" />
      </IconButton>
    </Tooltip>
  );
}

/** Mobile: opens the off-canvas drawer. */
export function SidebarMenuButton({ className }: { className?: string }) {
  const { drawerOpen, openDrawer } = useSidebar();
  return (
    <IconButton
      label="Open sidebar"
      aria-expanded={drawerOpen}
      aria-controls={SIDEBAR_ID}
      aria-keyshortcuts={SHORTCUT_ARIA}
      onClick={openDrawer}
      className={className}
    >
      <MenuIcon className="size-5" />
    </IconButton>
  );
}

/** Mobile: closes the drawer from inside it. */
export function SidebarCloseButton({ className }: { className?: string }) {
  const { closeDrawer } = useSidebar();
  return (
    <IconButton label="Close sidebar" onClick={closeDrawer} className={className}>
      <CloseIcon className="size-4.5" />
    </IconButton>
  );
}
