import json
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from ledgerline.response.schema import QueryResult

MAX_TURNS = 8
MAX_ROWS = 50
# refused: failed the injection guard; error: may never have been checked
_UNREPLAYED = {"refused", "error"}


class PriorTurn(BaseModel):
    """An earlier question in the conversation and what the run produced."""

    question: str
    answer: str | None
    sql: str | None
    result: QueryResult | None
    stop_reason: str


def history_messages(
    turns: Sequence[PriorTurn], max_turns: int = MAX_TURNS, max_rows: int = MAX_ROWS
) -> list[dict[str, Any]]:
    """User/assistant pairs for the last max_turns turns; tool calls are not replayed."""
    messages: list[dict[str, Any]] = []
    replayable = [t for t in turns if t.stop_reason not in _UNREPLAYED]
    # [-0:] would keep every turn
    for turn in replayable[-max_turns:] if max_turns else []:
        messages.append({"role": "user", "content": turn.question})
        messages.append({"role": "assistant", "content": _render(turn, max_rows)})
    return messages


def _render(turn: PriorTurn, max_rows: int) -> str:
    lines = [f"Answer: {turn.answer}" if turn.answer else f"No answer ({turn.stop_reason})."]
    if turn.sql:
        lines.append(f"SQL that ran:\n{turn.sql}")
    if turn.result is not None:
        result = turn.result
        shown = result.rows[:max_rows]
        more = result.row_count - len(shown)
        note = " (the query hit the row limit; more rows exist)" if result.truncated else ""
        lines.append(
            f"Result rows ({result.row_count} returned{note}), "
            f"columns {', '.join(c.name for c in result.columns)}:"
        )
        lines.extend(json.dumps(row, default=str) for row in shown)
        if more > 0:
            lines.append(f"... {more} more rows not shown here")
    return "\n".join(lines)
