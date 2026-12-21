# Running and contributing

## Run on Linux

This optional systemd user unit assumes a checkout at `~/elay-home`. Keep the token in the service user's private `~/secrets.env`. Use a separate unprivileged user on a shared server. Run the interactive pairing once in that account. Skip the first line below when you have already paired. Stop any foreground copy before starting the service.

```sh
sh start.sh setup
mkdir -p ~/.config/systemd/user
cp docs/elay-home.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now elay-home
systemctl --user is-active elay-home
```

**Upgrading from the single-folder release?** Stop the existing service and copy the updated unit again. It now launches `python -m elay_home --live`. Run `systemctl --user daemon-reload` and `systemctl --user restart elay-home`. Keep your existing `~/.elay-home/` directory and settings. Do not pair a second time.

The user manager must remain active. Depending on the server it may stop at logout. Confirm it runs after reconnecting. Use `systemctl --user stop elay-home` to stop. After upgrading, refresh the environment with `.venv/bin/python -m pip install -r requirements.txt` before restarting. The sample unit is optional. No service is installed by the launcher.

## Before publishing

1. Use a fresh checkout. Check each staged file, diff, Git author, email and image metadata. Keep the strict allowlist in `.gitignore`. Never force-add household data.
2. Run `sh start.sh demo`, `sh start.sh check` and `python3 -B -m unittest -q`. Only the demo and tests are appropriate for automation. A fresh bot in a private test group is required to verify delivery and permissions on Telegram.
3. In a separate development environment, run [Ruff](https://docs.astral.sh/ruff/), [Bandit](https://bandit.readthedocs.io/), [detect-secrets](https://github.com/Yelp/detect-secrets) and [pip-audit](https://github.com/pypa/pip-audit). Review any hits privately. Dependency checks send package names and versions to the advisory service.

```sh
ruff check .
ruff format --check --line-length 100 .
bandit -q -r elay_home
detect-secrets scan --no-verify
pip-audit --disable-pip --no-deps -r requirements.txt
```

[RTK](https://github.com/rtk-ai/rtk) compresses long test output in `sh start.sh check` when available. Run Python directly for full output. No global hooks or command-history indexes are part of setup. The runtime avoids model requests through explicit command routing, SQL totals and local timers. We do not claim a percentage of model savings.

## Repository description and topics

Suggested GitHub description — Self-hosted Telegram bot for families and housemates. Rotate chores, share groceries and track spending in one private topic. Try it offline with Python.

Suggested [topics](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/classifying-your-repository-with-topics) include `telegram-bot`, `self-hosted`, `household`, `chore-tracker`, `task-management`, `shopping-list`, `meal-planner`, `expense-tracker`, `python` and `sqlite`. Keep discovery material accurate as features change. The repository's [llms.txt](../llms.txt) is a reading guide following a [proposed convention](https://llmstxt.org/). Indexing by any specific service is not guaranteed.
