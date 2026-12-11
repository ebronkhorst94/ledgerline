# Prompt changelog

## answer_judge.v2 (2026-12-11)

- State: adds `supporting_queries`, the other queries the run executed (up to 6, 10 rows each), so findings from sanity-check queries can be verified.
- Rules: assumptions are judged by kind. Interpretations must be reasonable and implemented by the SQL; factual findings must be backed by a query; caveats that make figures approximate lower the score.
- Delta against v1 on the same inputs: findings backed by a query 0.72 → 0.91, unbacked 0.72 → 0.32, contradicted 0.71 → 0.15. Wrong numbers and off-topic answers stayed at 0.01–0.02.

## answer_judge.v1 (2026-12-11)

- First version: one Jev `noul` question asking whether the answer correctly answers the question, given the main SQL and its result.

## system.v3 (2026-12-11)

- Conversation memory: earlier turns are sent as user/assistant messages, and each assistant message lists the answer, the SQL that ran and up to 50 result rows. Context says so.
- Rules: answer a follow-up from earlier rows without tools when they hold the answer, citing the earlier SQL in `sql`. Query again for a different filter, column, grain or date range, or for rows that weren't returned.
- Output contract: `sql` may be an earlier turn's query.

## system.v2 (2026-12-11)

- Output contract: a JSON object (`answer`, `assumptions`, `confidence`, `sql`) instead of text plus a fenced `sql` block; sent with a JSON schema output format.
- Rules: assumed date ranges and interpretations go in `assumptions`; an unanswerable question gets `low` confidence.
- Rules: the cited query returns only the columns the answer reports; sanity checks run as separate queries. Without it, live runs added check columns (distinct counts, date ranges) to the cited query and every result displayed as `table`; with it, the three live checks displayed `single_value`, `single_value`, `category`.

## system.v1 (2026-12-11)

- First version: five sections (Role, Context, Tools, Rules, Output contract).
