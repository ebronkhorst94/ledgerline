from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack
from datetime import UTC, datetime
from typing import Protocol

import psycopg
from fastapi import Request

from ledgerline.agent.events import EventSink
from ledgerline.agent.factory import build_agent, error_result
from ledgerline.agent.history import PriorTurn
from ledgerline.agent.result import AgentResult
from ledgerline.agent.runlog import BestEffortRunLog, MetricsRunLog, PgRunLog
from ledgerline.api.agent_resources import AgentResources
from ledgerline.config import Settings
from ledgerline.conversations.store import ConversationStore, PgConversationStore
from ledgerline.corpus.ports import IngestRunReader
from ledgerline.corpus.postgres import PgIngestRunStore
from ledgerline.db import Role, conninfo
from ledgerline.dbt_metadata.loader import ArtifactsNotFoundError
from ledgerline.guardrails.injection import InputGuard
from ledgerline.guardrails.judge import AnswerJudge
from ledgerline.llm.client import LLMClient

ARTIFACTS_MISSING = "dbt artifacts not built: run `make up`"


class AgentRunner(Protocol):
    def __call__(
        self,
        question: str,
        on_event: EventSink | None = None,
        history: Sequence[PriorTurn] = (),
    ) -> tuple[AgentResult, Sequence[str]]: ...


Connect = Callable[[Role], psycopg.Connection]


def get_run_reader(request: Request) -> Iterator[IngestRunReader]:
    with request.app.state.pool.connection() as conn:
        yield PgIngestRunStore(conn)


def get_clock() -> Callable[[], datetime]:
    return lambda: datetime.now(UTC)


def make_runner(
    settings: Settings,
    resources: AgentResources,
    llm: LLMClient,
    connect: Connect | None = None,
    input_guard: InputGuard | None = None,
    answer_judge: AnswerJudge | None = None,
) -> AgentRunner:
    """Connections open inside the call, so connection failures surface as 503 from the route."""

    def _connect(role: Role) -> psycopg.Connection:
        return psycopg.connect(conninfo(settings, role), autocommit=True)

    open_conn = connect or _connect

    def run(
        question: str,
        on_event: EventSink | None = None,
        history: Sequence[PriorTurn] = (),
    ) -> tuple[AgentResult, Sequence[str]]:
        with ExitStack() as stack:
            agent_ro = stack.enter_context(open_conn("agent_ro"))
            rag_rw = stack.enter_context(open_conn("rag_rw"))
            run_log = MetricsRunLog(
                BestEffortRunLog(PgRunLog(stack.enter_context(open_conn("app_rw"))))
            )
            try:
                project = resources.project()
                embedder = resources.embedder()
                system = resources.system_prompt()
            except Exception as exc:
                error = (
                    ARTIFACTS_MISSING
                    if isinstance(exc, ArtifactsNotFoundError)
                    else f"agent resources unavailable: {exc}"
                )
                result = error_result(question, settings.prompt_version, error)
                run_log.record(result)
                return result, []
            agent = build_agent(
                settings,
                llm=llm,
                project=project,
                embedder=embedder,
                system=system,
                agent_ro=agent_ro,
                rag_rw=rag_rw,
                run_log=run_log,
                input_guard=input_guard,
                answer_judge=answer_judge,
            )
            return agent.run(question, on_event, history), [m.name for m in project.models]

    return run


def get_conversation_store(request: Request) -> ConversationStore:
    return PgConversationStore(request.app.state.pool)


def get_agent_runner(request: Request) -> AgentRunner:
    state = request.app.state
    return make_runner(
        state.settings,
        state.agent_resources,
        state.llm,
        input_guard=state.input_guard,
        answer_judge=state.answer_judge,
    )
