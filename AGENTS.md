# Elay Home contributor guide

The public project is self-contained. Work inside this checkout. Use synthetic data for examples and tests. Do not inspect real chat history, local settings, secret files or household databases.

## Offline development

- Run `sh start.sh demo` to replay the ordered scenarios in `examples.json` against SQLite in memory. Fields are `intent`, `person` (1 or 2 in the offline demo), `message` and `contains` (a required substring of Elay's answer). Use `sh start.sh try` to test buttons and `/switch` locally.
- Run `python3 -B -m unittest -q` for direct feedback or `sh start.sh check` with optional RTK compression. These modes need no Telegram token. Keep tests offline with a fake transport.
- Live mode and setup contact Telegram. Only the operator should run them against a new dedicated bot. Never request credentials in chat.
- Preserve the strict publication allowlist. Add only named source files, tests and sanitized documentation. Keep generated databases and configuration outside the checkout.

## Code map

- `start.sh` chooses an interpreter. `setup_home.py` pairs invited accounts. `settings.py` validates synthetic defaults and live configuration.
- `bot.py` verifies scope and routes messages. `telegram_ui.py` verifies membership, author and buttons. Preserve these checks on every new path, including reminders.
- `english.py` handles English messages and buttons. `panel.py` provides draft ownership and expiration.
- `tasks.py` shares completion logic between text and buttons. Daily mode 0 means once, 1 means daily until done, 2 rotates on completion. Keep old button presses idempotent.
- `storage.py`, `expenses.py`, `gifts.py` and `basket.py` manage shared state. Money is stored in integer kopecks. Calendar operations use the configured time zone.
