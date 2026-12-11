import { useLayoutEffect, useSyncExternalStore } from "react";
import {
  SIDEBAR_ATTRIBUTE,
  SIDEBAR_STORAGE_KEY,
  type SidebarPreference,
} from "./sidebar-preference";

function readStorage(): SidebarPreference {
  try {
    return localStorage.getItem(SIDEBAR_STORAGE_KEY) === "collapsed" ? "collapsed" : "expanded";
  } catch {
    return "expanded";
  }
}

function applyAttribute(preference: SidebarPreference) {
  document.documentElement.setAttribute(SIDEBAR_ATTRIBUTE, preference);
}

let current: SidebarPreference | null = null;
const listeners = new Set<() => void>();

function getSnapshot(): SidebarPreference {
  current ??= readStorage();
  return current;
}

const getServerSnapshot = (): SidebarPreference => "expanded";

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (event: StorageEvent) => {
    if (event.key !== SIDEBAR_STORAGE_KEY) return;
    current = readStorage();
    applyAttribute(current);
    listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

function setSidebarPreference(preference: SidebarPreference) {
  current = preference;
  try {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, preference);
  } catch {}
  applyAttribute(preference);
  listeners.forEach((listener) => listener());
}

/**
 * Hydrates as "expanded" (server snapshot), then reads localStorage. Layout is
 * driven by the <html> attribute, so only ARIA state updates after hydration.
 */
export function useSidebarPreference() {
  const preference = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);

  // React clears <html> attributes on the dev Strict Mode remount; no-op in production.
  useLayoutEffect(() => applyAttribute(getSnapshot()), []);

  return [preference, setSidebarPreference] as const;
}
