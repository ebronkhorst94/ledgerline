import type { SuggestedQuestion } from "../types";

type SuggestedQuestionsProps = {
  questions: readonly SuggestedQuestion[];
  onPick: (question: SuggestedQuestion) => void;
};

export function SuggestedQuestions({ questions, onPick }: SuggestedQuestionsProps) {
  return (
    <section aria-labelledby="suggested-questions-heading">
      <h2 id="suggested-questions-heading" className="sr-only">
        Popular questions
      </h2>
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {questions.map((question) => (
          <li key={question.id} className="flex">
            <button
              type="button"
              onClick={() => onPick(question)}
              className="flex w-full flex-col gap-1.5 rounded-card border border-line bg-surface px-4 py-3.5 text-left text-ink transition-colors duration-150 hover:border-line-strong hover:bg-surface-subtle"
            >
              <span className="text-sm font-medium">{question.title}</span>
              <span className="text-xs text-muted">{question.models.join(" · ")}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
