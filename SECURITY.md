# Security and privacy

Elay Home assumes one trusted host, a trusted household and a new private Telegram group. Each person can read and modify shared records. This is a household tool. It has no isolation between participants.

## Boundaries

- The bot polls the [Telegram Bot API](https://core.telegram.org/bots/api#getupdates) over HTTPS. It has no public HTTP listener. Telegram retains messages according to its own settings. The bot can receive other updates when it is an administrator. Keep the whole group private.
- Pairing requires a fresh command from each invited account in the same topic, a private forum containing exactly the household and the bot, and local confirmation. Numbered commands are slot labels, not secrets. Compare the displayed group, names and numeric IDs before accepting. A display name alone cannot identify someone. Never reuse an existing bot or import its queue.
- Live handlers check the group, topic, sender and membership. Before posting shared data, the bot checks that every enrolled account is still present, that there are no extra members and that the group is private. Membership changes can race a send. Anyone invited to the group may see old history. Stop the process before changing members, visibility or ownership. Use `sh start.sh invite` to add people. If someone leaves, revoke their group access in Telegram. To continue with fewer members, use a fresh private group, a new bot and an empty data directory. Keep old data private. Never reuse or reorder account slots.
- Only a card's creator may act on a pending draft. Shared tasks, shopping items and expenses can be changed by any participant. The app keeps the latest polling offset. Delivery after an interrupted network request may repeat.
- The account paired in slot 1 manages the household's features. All participants share enabled sections, including any first-foods plan and marks. Turning off a section keeps its data in SQLite and leaves existing Telegram messages visible. Anyone in the group may see the settings editor. Use feature selection to simplify the bot, never to hide records from other members.
- The process reads the bot token from `~/secrets.env`. Prefer a dedicated local user whose secrets file contains only this bot's entry. Protect the file with mode 600 and the data directory with mode 700. Anyone with the token can operate the bot. Revoke a leaked token in [BotFather](https://t.me/BotFather), replace it in the private file and restart.
- Files in `~/.elay-home/` include `settings.json` and `home.sqlite`. They contain Telegram IDs, names, time zone, spending limits, item text, records, reminders and temporary drafts. Completed and cancelled records can remain in SQLite. There is no built-in encryption or cloud backup. Protect the host, use disk encryption and keep backups private. Only copy the database after stopping the process.
- Avoid real medical information, credentials, bank documents and details about children. Never post raw logs, secrets, screenshots of your household, settings or databases with bug reports.

## Reporting problems

For a security concern, use GitHub's private security reporting option if enabled. If unavailable, request a private contact channel without posting sensitive details. Share a small synthetic example, affected version and expected behavior. See [the maintainer checklist](docs/maintainers.md) for release checks. Automated checks cannot guarantee that code is free of defects.
