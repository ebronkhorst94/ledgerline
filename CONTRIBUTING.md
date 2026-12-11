# Contributing to ledgerline

Thanks for your interest in ledgerline. This guide covers how to propose changes and what a pull request needs before it can merge.

## Before you start

- Read the [README](README.md) for what ledgerline does.
- For anything larger than a small fix, **open an issue first** so the approach can be agreed before you write code.

## Development setup

The stack is Python 3.12 managed with [`uv`](https://docs.astral.sh/uv/), Postgres 16 with pgvector, dbt, Flyway and Grafana LGTM, all run through Docker Compose.

The only host requirement is Docker. dbt, pytest, ruff and mypy run in a `dev` container.

```bash
cp .env.example .env      # set passwords; never commit .env
make up                   # postgres, flyway, grafana lgtm, api, web; dbt + corpus ingest on first run
make wait-corpus          # block until /corpus/status is ready
make test                 # unit + integration tests (needs the stack up)
make lint                 # ruff + mypy --strict
```

Other targets: `make down`, `make reset` (drops volumes), `make dbt-build`, `make reindex`, `make seed`, `make migrate`, `make db-info`, `make psql`. The UI is on http://localhost:3100, Grafana on http://localhost:3000 and the API on http://localhost:8080/health. If a host port is taken, change `POSTGRES_HOST_PORT`, `WEB_HOST_PORT` or `API_HOST_PORT` in `.env`.

## Workflow

1. Fork the repository and create a branch from `main` using one of these prefixes:
   - `feature/<slug>`: new functionality
   - `bugfix/<slug>`: a fix for a reported bug
   - `task/<slug>`: chores, docs, refactors, CI
2. Keep each pull request focused on one change.
3. Rebase on the latest `main` before opening the PR. `main` requires a linear history, so PRs are squash- or rebase-merged.
4. Fill in the pull request template, including how you verified the change.

## Pull request checklist

- [ ] `ruff` and `mypy --strict` pass on `src/`.
- [ ] `pytest` passes, and new behaviour has tests.
- [ ] No secrets, keys or `.env` files are committed. New variables are added to `.env.example` with a placeholder.
- [ ] Applied Flyway `V` migrations are never edited. Add a new version instead.
- [ ] Changes to `prompts/` add a new versioned file and a `prompts/CHANGELOG.md` entry.
- [ ] No invented numbers. Figures in the README come from real runs only.

## Reviews and merging

- `main` is protected: changes go through a pull request with at least one approving review from a code owner, and all review conversations must be resolved.
- Force-pushes to and deletion of `main` are blocked.
- Merged branches are deleted automatically.

## Reporting bugs and requesting features

Use the [issue templates](https://github.com/ebronkhorst94/ledgerline/issues/new/choose). For security vulnerabilities, **don't open a public issue**: follow [`SECURITY.md`](SECURITY.md).

## Licensing of contributions

ledgerline is licensed under the [Apache License 2.0](LICENSE). Under section 5 of that license, any contribution you intentionally submit is licensed under the same terms, with no additional conditions.

## Code of conduct

Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
