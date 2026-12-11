"use client";

import {
  createContext,
  use,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { DESKTOP_MEDIA_QUERY } from "./sidebar-preference";
import { useSidebarPreference } from "./use-sidebar-preference";

type SidebarContextValue = {
  /** Desktop rail mode, persisted. */
  collapsed: boolean;
  toggleCollapsed: () => void;
  /** Mobile off-canvas drawer, not persisted. */
  drawerOpen: boolean;
  openDrawer: () => void;
  closeDrawer: () => void;
  /** Collapses on desktop, opens/closes the drawer on mobile. */
  toggle: () => void;
};

const SidebarContext = createContext<SidebarContextValue | null>(null);

export function useSidebar(): SidebarContextValue {
  const value = use(SidebarContext);
  if (!value) throw new Error("useSidebar must be used inside <SidebarProvider>");
  return value;
}

function isToggleShortcut(event: KeyboardEvent): boolean {
  return (
    (event.metaKey || event.ctrlKey) &&
    !event.altKey &&
    !event.shiftKey &&
    !event.repeat &&
    event.key.toLowerCase() === "b"
  );
}

export function SidebarProvider({ children }: { children: ReactNode }) {
  const [preference, setPreference] = useSidebarPreference();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const collapsed = preference === "collapsed";

  const toggleCollapsed = useCallback(
    () => setPreference(collapsed ? "expanded" : "collapsed"),
    [collapsed, setPreference],
  );
  const openDrawer = useCallback(() => setDrawerOpen(true), []);
  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  const toggle = useCallback(() => {
    if (window.matchMedia(DESKTOP_MEDIA_QUERY).matches) toggleCollapsed();
    else setDrawerOpen((open) => !open);
  }, [toggleCollapsed]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || !isToggleShortcut(event)) return;
      event.preventDefault();
      toggle();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [toggle]);

  useEffect(() => {
    const desktop = window.matchMedia(DESKTOP_MEDIA_QUERY);
    const onChange = () => {
      if (desktop.matches) setDrawerOpen(false);
    };
    desktop.addEventListener("change", onChange);
    return () => desktop.removeEventListener("change", onChange);
  }, []);

  const value = useMemo(
    () => ({ collapsed, toggleCollapsed, drawerOpen, openDrawer, closeDrawer, toggle }),
    [collapsed, toggleCollapsed, drawerOpen, openDrawer, closeDrawer, toggle],
  );

  return <SidebarContext value={value}>{children}</SidebarContext>;
}
