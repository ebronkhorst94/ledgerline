from collections.abc import Collection

from ledgerline.agent.result import AgentResult
from ledgerline.response.models_queried import models_queried
from ledgerline.response.schema import Answer, AskResponse, RunUsage


def build_response(result: AgentResult, model_names: Collection[str]) -> AskResponse:
    answer = None
    if result.stop_reason == "final_answer" and result.answer is not None:
        answer = Answer(
            text=result.answer,
            assumptions=result.assumptions,
            confidence=result.judge_confidence,
            confidence_score=result.judge_score,
        )
    elif result.stop_reason == "refused" and result.answer is not None:
        answer = Answer(text=result.answer, assumptions=[], confidence=None, confidence_score=None)
    return AskResponse(
        run_id=result.run_id,
        question=result.question,
        stop_reason=result.stop_reason,
        error=result.error,
        answer=answer,
        result=result.result,
        sql=result.sql,
        sql_matches=result.sql_matches,
        models=models_queried(result.sql, model_names),
        usage=RunUsage(
            steps=result.steps,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=None if result.cost_usd is None else float(result.cost_usd),
            model=result.model,
        ),
        prompt_version=result.prompt_version,
        trace_id=result.trace_id,
    )
