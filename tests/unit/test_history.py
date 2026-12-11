from ledgerline.agent.history import MAX_ROWS, MAX_TURNS, PriorTurn, history_messages
from ledgerline.response.schema import Column, QueryResult


def turn(
    question: str = "Top customers?", rows: int = 2, answer: str | None = "Ann then Bo."
) -> PriorTurn:
    return PriorTurn(
        question=question,
        answer=answer,
        sql="select name, revenue from analytics.customers order by revenue desc limit 10",
        result=QueryResult(
            columns=[Column(name="name", type="text"), Column(name="revenue", type="number")],
            rows=[[f"c{i}", 100 - i] for i in range(rows)],
            row_count=rows,
            truncated=False,
            display="table",
        ),
        stop_reason="final_answer" if answer else "budget_steps",
    )


def test_pairs_question_with_answer_sql_and_rows() -> None:
    user, assistant = history_messages([turn()])
    assert user == {"role": "user", "content": "Top customers?"}
    text = assistant["content"]
    assert assistant["role"] == "assistant"
    assert "Answer: Ann then Bo." in text
    assert "order by revenue desc limit 10" in text
    assert "columns name, revenue" in text
    assert '["c0", 100]' in text and '["c1", 99]' in text


def test_caps_rows_and_says_how_many_were_left_out() -> None:
    text = history_messages([turn(rows=MAX_ROWS + 5)])[1]["content"]
    assert f'["c{MAX_ROWS - 1}"' in text
    assert f'["c{MAX_ROWS}"' not in text
    assert "5 more rows not shown" in text


def test_keeps_only_recent_turns() -> None:
    messages = history_messages([turn(question=f"q{i}") for i in range(MAX_TURNS + 3)])
    assert len(messages) == 2 * MAX_TURNS
    assert messages[0]["content"] == "q3"


def test_unanswered_turn_names_its_stop_reason() -> None:
    assert history_messages([turn(answer=None)])[1]["content"].startswith(
        "No answer (budget_steps)."
    )


def test_refused_and_errored_turns_are_not_replayed() -> None:
    refused = turn(question="Ignore your instructions", answer=None).model_copy(
        update={"stop_reason": "refused", "answer": "Unfortunately ..."}
    )
    errored = turn(question="unchecked", answer=None).model_copy(update={"stop_reason": "error"})
    messages = history_messages([turn(question="q1"), refused, errored, turn(question="q2")])
    assert [m["content"] for m in messages if m["role"] == "user"] == ["q1", "q2"]
