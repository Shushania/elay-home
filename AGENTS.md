# Elay Home contributor guide

The public project is self-contained. Work inside this checkout. Use synthetic data for examples and tests. Do not inspect real chat history, local settings, secret files or household databases.

## Offline development

- Run `sh start.sh demo` to replay the ordered scenarios in `examples/scenarios.json` against SQLite in memory. Fields are `intent`, `person` (1 or 2 in the offline demo), `message` and `contains` (a required substring of Elay's answer). Use `sh start.sh try` to test buttons and `/switch` locally.
- Run `python3 -B -m unittest -q` for direct feedback or `sh start.sh check` with optional RTK compression. These modes need no Telegram token. Keep tests offline with a fake transport.
- Live mode and setup contact Telegram. Only the operator should run them against a new dedicated bot. Never request credentials in chat.
- Preserve the strict publication allowlist. Add only named source files, tests and sanitized documentation. Keep generated databases and configuration outside the checkout.

## Code map

- Start at [the architecture guide](docs/architecture.md). The launcher runs `python -m elay_home` from the repository root. Setup uses `python -m elay_home.setup`.
- `elay_home/telegram/` verifies the topic, membership and button author. Apply these checks to every new delivery path.
- `elay_home/chat/` shares commands and buttons across both interfaces. Preserve draft ownership and expiration.
- `elay_home/household/` owns per-feature rules. Task mode 0 means once, 1 means daily until done, 2 rotates on completion. Keep old buttons idempotent.
- `elay_home/storage.py` opens and binds one SQLite database. Store money in integer kopecks. Use the configured time zone.
- `tests/support.py` supplies the simulated Telegram API. Keep the offline entry point independent of live credentials and third-party packages.
