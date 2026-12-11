// Parses every backend-built example AskResponse with the generated Zod schema.
// Run via `make schema-check`; exits 1 if any example fails.
// Imports the .ts module directly: Node strips its type-only syntax.
import { readFile } from "node:fs/promises";
import { z } from "zod";
import { askResponseSchema } from "../features/chat/ask-response.ts";

const examplesFile = new URL("../features/chat/ask-response.examples.json", import.meta.url);
const examples = JSON.parse(await readFile(examplesFile, "utf8"));

if (!Array.isArray(examples) || examples.length === 0) {
  console.error("ask-response.examples.json must be a non-empty array");
  process.exit(1);
}

let failures = 0;
for (const [index, example] of examples.entries()) {
  const parsed = askResponseSchema.safeParse(example);
  if (parsed.success) continue;
  failures += 1;
  console.error(`example ${index} (${example?.stop_reason}) failed:\n${z.prettifyError(parsed.error)}`);
}

if (failures > 0) process.exit(1);
console.log(`ask contract ok: ${examples.length} examples parse with askResponseSchema`);
