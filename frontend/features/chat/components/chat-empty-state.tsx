import { ChatSession } from "./chat-session";
import { TrustNotes } from "./trust-notes";

export function ChatEmptyState() {
  return (
    <div className="flex w-full max-w-content flex-col gap-7">
      <div className="flex flex-col items-center gap-3 text-center">
        <h1 className="text-display-sm font-semibold sm:text-display">Ask your data a question</h1>
        <p className="max-w-subcopy text-lead text-muted">
          Answers come from your dbt models, with the SQL that ran and the sources it used.
        </p>
      </div>
      <ChatSession />
      <TrustNotes />
    </div>
  );
}
