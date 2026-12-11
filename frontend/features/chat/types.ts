export type SuggestedQuestion = {
  id: string;
  /** Card heading. */
  title: string;
  /** Question asked when the card is picked. */
  prompt: string;
  /** dbt models the answer is expected to draw on. */
  models: readonly string[];
};

export type QuestionSubmission = {
  question: string;
};
