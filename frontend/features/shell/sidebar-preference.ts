export type SidebarPreference = "expanded" | "collapsed";

export const SIDEBAR_ID = "app-sidebar";
export const DESKTOP_MEDIA_QUERY = "(min-width: 48rem)";
export const SIDEBAR_STORAGE_KEY = "ledgerline:sidebar";
export const SIDEBAR_ATTRIBUTE = "data-sidebar";

/** Applies the stored preference to <html> during HTML parsing, before first paint. */
export const sidebarPreferenceScript = `try{if(localStorage.getItem(${JSON.stringify(
  SIDEBAR_STORAGE_KEY,
)})==="collapsed")document.documentElement.setAttribute("${SIDEBAR_ATTRIBUTE}","collapsed")}catch(e){}`;
