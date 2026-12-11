import type { QueryResult } from "../ask-response";
import { formatCell } from "../format";

export function ResultView({ result }: { result: QueryResult }) {
  if (result.display === "empty") {
    return <p className="text-sm text-muted">The query returned no rows.</p>;
  }

  if (result.display === "single_value") {
    const column = result.columns[0];
    const value = result.rows[0]?.[0] ?? null;
    return (
      <div className="inline-flex flex-col gap-1 rounded-card border border-line bg-surface-subtle px-5 py-4">
        <span className="font-mono text-xs text-muted">{column?.name}</span>
        <span className="text-display-sm font-semibold text-ink tabular-nums">
          {formatCell(value, column?.type ?? "other", column?.name)}
        </span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto rounded-card border border-line">
        <table aria-label="Query result" className="w-full text-left text-sm">
          <thead className="bg-surface-subtle">
            <tr>
              {result.columns.map((column, j) => (
                <th
                  key={`${column.name}-${j}`}
                  scope="col"
                  className={`px-3 py-2 font-mono text-xs font-medium text-muted ${column.type === "number" ? "text-right" : ""}`}
                >
                  {column.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.rows.map((row, i) => (
              <tr key={i} className="border-t border-line">
                {row.map((cell, j) => {
                  const column = result.columns[j];
                  return (
                    <td
                      key={j}
                      className={`px-3 py-2 text-ink ${column?.type === "number" ? "text-right tabular-nums" : ""}`}
                    >
                      {formatCell(cell, column?.type ?? "other", column?.name)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted">
        {result.truncated
          ? `Showing the first ${result.row_count} rows; the query returned more.`
          : `${result.row_count} ${result.row_count === 1 ? "row" : "rows"}`}
        {(result.display === "category" || result.display === "time_series") &&
          ` · chart view (${result.display === "category" ? "bar" : "line"}) coming soon`}
      </p>
    </div>
  );
}
