import argparse
import sys
from contextlib import ExitStack

import psycopg

from ledgerline.agent.factory import build_agent
from ledgerline.agent.prompt import load_prompt
from ledgerline.agent.runlog import MetricsRunLog, PgRunLog
from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.dbt_metadata.loader import load_project
from ledgerline.embeddings.factory import build_embedder
from ledgerline.guardrails.injection import build_input_guard
from ledgerline.guardrails.judge import build_answer_judge
from ledgerline.llm.client import AnthropicClient
from ledgerline.response.build import build_response
from ledgerline.response.schema import AskResponse
from ledgerline.telemetry import setup_metrics, setup_tracing, shutdown_metrics, shutdown_tracing


def format_response(response: AskResponse) -> str:
    usage = response.usage
    cost = "unknown" if usage.cost_usd is None else f"${usage.cost_usd:.4f}"
    answer = response.answer
    lines = [f"Answer:  {answer.text if answer else '(no answer)'}"]
    if answer:
        if answer.assumptions:
            lines.append("Assumptions:")
            lines.extend(f"  - {a}" for a in answer.assumptions)
        judged = (
            "unavailable"
            if answer.confidence is None
            else (f"{answer.confidence} ({answer.confidence_score:.2f}, judged by Jev)")
        )
        lines.append(f"Confidence: {judged}")
    if response.result:
        lines.append(f"Display: {response.result.display}")
    lines += [
        f"Models:  {', '.join(response.models) or '-'}",
        f"SQL:     {response.sql or '-'}",
        f"Steps:   {usage.steps}   Stop: {response.stop_reason}   "
        f"Tokens: {usage.input_tokens:,} in / {usage.output_tokens:,} out   Cost: {cost}",
        f"Run:     {response.run_id}",
    ]
    if response.error:
        lines.append(f"Error:   {response.error}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ledgerline.cli")
    parser.add_argument("question")
    question = parser.parse_args(argv).question.strip()
    if not question:
        print("question must not be empty", file=sys.stderr)
        return 2

    try:
        settings = get_settings()
        setup_metrics(settings, "ledgerline-cli")
        setup_tracing(settings, "ledgerline-cli")
        with ExitStack() as stack:
            stack.callback(shutdown_metrics)
            stack.callback(shutdown_tracing)
            agent_ro = stack.enter_context(
                psycopg.connect(conninfo(settings, "agent_ro"), autocommit=True)
            )
            rag_rw = stack.enter_context(
                psycopg.connect(conninfo(settings, "rag_rw"), autocommit=True)
            )
            app_rw = stack.enter_context(
                psycopg.connect(conninfo(settings, "app_rw"), autocommit=True)
            )
            project = load_project(settings.dbt_target_dir)
            agent = build_agent(
                settings,
                llm=AnthropicClient(settings),
                project=project,
                embedder=build_embedder(settings),
                system=load_prompt(settings.prompt_version, settings.prompts_dir),
                agent_ro=agent_ro,
                rag_rw=rag_rw,
                run_log=MetricsRunLog(PgRunLog(app_rw)),
                input_guard=build_input_guard(settings),
                answer_judge=build_answer_judge(settings),
            )
            response = build_response(agent.run(question), [m.name for m in project.models])
    except Exception as exc:
        print(f"run failed: {exc}", file=sys.stderr)
        return 2

    print(format_response(response))
    return 0 if response.stop_reason == "final_answer" else 1


if __name__ == "__main__":
    sys.exit(main())
