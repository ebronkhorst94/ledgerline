# Security policy

## Supported versions

Only the latest commit on `main` receives security fixes.

## Reporting a vulnerability

**Please don't report security vulnerabilities through public issues, discussions or pull requests.**

Report them privately through GitHub's [private vulnerability reporting](https://github.com/ebronkhorst94/ledgerline/security/advisories/new). Include:

- a description of the issue and its impact,
- steps to reproduce, or a proof of concept,
- the affected commit or version.

You can expect an acknowledgement within 5 working days. Once the issue is confirmed, a fix and advisory will be coordinated with you before public disclosure.

## Scope

Areas of particular interest, given what ledgerline does:

- bypasses of the SQL guard or the read-only `agent_ro` database role,
- prompt-injection paths that lead to tool misuse or data exfiltration,
- PII leaking past the redaction layer into answers, traces or logs,
- secrets exposed through configuration, logs or telemetry.
