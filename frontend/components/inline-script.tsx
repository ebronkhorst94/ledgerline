"use client";

/**
 * Runs `html` once while the server HTML is parsed, before first paint.
 * On the client the tag is inert (`text/plain`) so React never re-executes it.
 */
export function InlineScript({ html }: { html: string }) {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
