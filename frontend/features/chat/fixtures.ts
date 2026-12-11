import type { SuggestedQuestion } from "./types";

/** Starter questions per indexed dbt project, keyed by the project name the corpus reports. */
export const suggestedQuestionsByDataset: Readonly<Record<string, readonly SuggestedQuestion[]>> = {
  jaffle_shop: [
    {
      id: "revenue-by-store",
      title: "Revenue by store",
      prompt: "What was revenue by store location?",
      models: ["orders", "locations"],
    },
    {
      id: "food-vs-drink-revenue",
      title: "Food vs drink revenue",
      prompt: "How much revenue came from food versus drinks?",
      models: ["order_items", "products"],
    },
    {
      id: "returning-vs-new-customers",
      title: "Returning vs new customers",
      prompt: "How many customers are returning versus new?",
      models: ["customers"],
    },
    {
      id: "gross-profit-by-month",
      title: "Gross profit by month",
      prompt: "What was gross profit by month?",
      models: ["orders"],
    },
  ],
};

export function suggestedQuestionsFor(datasetName: string | null): readonly SuggestedQuestion[] {
  return (datasetName && suggestedQuestionsByDataset[datasetName]) || [];
}
