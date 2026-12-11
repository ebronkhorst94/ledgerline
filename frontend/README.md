# ledgerline frontend

Next.js app for ledgerline. Requests flow **client component → TanStack Query → `/api/*` → FastAPI**.

```bash
cp .env.example .env.local   # API_URL, defaults to http://localhost:8080
pnpm install
pnpm dev                     # http://localhost:3000 (use --port if Grafana holds 3000)
```

The backend must be running (`make up` in the repo root).

## Layout

```
app/                      routes, root layout (AppShell + sidebar pre-paint script), Providers
components/
  ui/                     primitives: Button/buttonStyles, IconButton, Tooltip, Kbd, icons
  brand-mark.tsx          ledgerline logo mark
  inline-script.tsx       runs a script during HTML parsing, before hydration
  query-boundary.tsx      client-only Suspense + error boundary
features/<name>/
  api.ts                  zod schema + typed fetcher (calls apiFetch)
  queries.ts              query keys, queryOptions, hooks
  types.ts, fixtures.ts   domain types; static data until the API serves it
  components/             feature UI (server by default, "use client" where interactive)
features/
  shell/                  AppShell, Sidebar (desktop rail / mobile drawer), TopBar, sidebar state
  chat/                   empty state: Composer, SuggestedQuestions, TrustNotes
  conversations/          recent question history
  workspace/              active dataset card
  health/                 API health pill
lib/
  api/client.ts           apiFetch: /api prefix, JSON, ApiError, zod validation
  query/query-client.ts   QueryClient defaults; one per SSR request, one per browser
  hooks/                  useFocusTrap, useBodyScrollLock, useIsMac
  cn.ts                   class name joiner
```

`/api/*` is rewritten to `API_URL` in `next.config.ts`, so the browser stays same-origin and the backend needs no CORS.

Brand colours, type scale, layout sizes, radii and shadows are Tailwind theme tokens in `app/globals.css` (`text-ink`, `bg-teal`, `text-display`, `w-sidebar`, `max-w-content`, `rounded-card`, `shadow-composer`, …). The default Tailwind palette is disabled so only brand colours are available. Focus rings and `prefers-reduced-motion` are handled globally in the base layer. Brand icons are served from `public/`.

### Sidebar

- From `md` (768px) up the sidebar is an in-flow column that collapses to a 64px rail. The choice is stored in `localStorage` (`ledgerline:sidebar`).
- Below `md` it is a modal drawer with a backdrop, focus trap, Escape to close and body scroll lock. The rest of the page is `inert` while it is open.
- ⌘B / Ctrl+B toggles whichever mode is active.
- No hydration mismatch: an inline `<head>` script sets `data-sidebar="collapsed"` on `<html>` before first paint, and CSS reads it through the `collapsed:` Tailwind variant (`md:collapsed:w-rail`). React reads the same value through `useSyncExternalStore` with an `"expanded"` server snapshot, so only ARIA state updates after hydration.

### Chat (placeholder)

`ChatStarter` holds the draft. Picking a suggested question fills the composer. Enter sends, Shift+Enter adds a newline and IME composition is respected. Submitting calls the typed `onSubmit({ question })` prop, which logs in development by default. Nothing is sent to the API yet.

To add a feature, copy `features/health/`.
