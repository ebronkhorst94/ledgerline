// Inlined at build time; the browser opens Grafana directly, so this is the host-visible origin.
const grafanaUrl = (process.env.NEXT_PUBLIC_GRAFANA_URL ?? "http://localhost:3000").replace(/\/$/, "");

/** Grafana Explore on the Tempo datasource, opened at one trace. */
export function traceUrl(traceId: string): string {
  const panes = {
    trace: {
      datasource: "tempo",
      queries: [
        {
          refId: "A",
          datasource: { type: "tempo", uid: "tempo" },
          queryType: "traceql",
          query: traceId,
        },
      ],
      range: { from: "now-7d", to: "now" },
    },
  };
  const params = new URLSearchParams({ schemaVersion: "1", orgId: "1", panes: JSON.stringify(panes) });
  return `${grafanaUrl}/explore?${params.toString()}`;
}
