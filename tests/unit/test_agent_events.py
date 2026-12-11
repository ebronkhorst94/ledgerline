import json

import pytest

from ledgerline.agent.events import AnswerTextExtractor, tool_finished
from ledgerline.response.schema import Column, QueryResult
from ledgerline.tools.registry import ToolOutcome


def stream(text: str, size: int) -> str:
    extractor = AnswerTextExtractor()
    return "".join(extractor.feed(text[i : i + size]) for i in range(0, len(text), size))


@pytest.mark.parametrize("size", [1, 2, 3, 5, 64])
def test_extracts_answer_across_any_chunking(size: int) -> None:
    answer = 'Revenue was $1,204 — "net" of tax.\nSee \\ notes 🚀 café'
    payload = json.dumps(
        {"answer": answer, "assumptions": ["x"], "confidence": "high", "sql": None},
        ensure_ascii=True,
    )
    assert stream(payload, size) == answer


def test_ignores_text_that_is_not_a_final_answer() -> None:
    extractor = AnswerTextExtractor()
    assert extractor.feed("Let me check the orders model.") == ""
    assert extractor.feed('{"answer": "no"}') == ""
    assert not extractor.emitted


def test_stops_at_end_of_answer_string() -> None:
    extractor = AnswerTextExtractor()
    assert extractor.feed('{"answer": "Hi", "assumptions": ["a"') == "Hi"
    assert extractor.feed(', "b"]}') == ""
    assert extractor.emitted


def test_tool_finished_summaries() -> None:
    rows = QueryResult(
        columns=[Column(name="n", type="number")],
        rows=[[1]],
        row_count=1,
        truncated=False,
        display="single_value",
    )
    sql = ToolOutcome(tool_use_id="t1", content="{}", is_error=False, result=rows)
    docs = ToolOutcome(tool_use_id="t2", content='[{"key": "a"}, {"key": "b"}]', is_error=False)
    err = ToolOutcome(tool_use_id="t3", content='{"error": "bad column"}', is_error=True)
    assert tool_finished("run_sql", sql, 5).summary == "1 row"
    assert tool_finished("search_docs", docs, 5).summary == "2 results"
    failed = tool_finished("run_sql", err, 7)
    assert failed.is_error and failed.summary == "bad column" and failed.id == "t3"
    assert failed.duration_ms == 7
