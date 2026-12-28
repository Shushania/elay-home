<p align="center">
  <img src="docs/elay.png" width="112" alt="Elay, a black cat with a key and a household notebook">
</p>

<h1 align="center">Elay Home</h1>
<p align="center"><strong>A self-hosted Telegram bot for families and housemates.</strong><br>
Pick the tools your household needs. Start with a shared grocery list and add chores or expenses later, all in one private Telegram topic.</p>

<p align="center"><a href="#try-it-offline">Try it offline</a> · <a href="#choose-your-features">Choose features</a> · <a href="#set-up-telegram">Set up Telegram</a> · <a href="docs/architecture.md">Architecture</a> · <a href="SECURITY.md">Privacy</a> · <a href="LICENSE">MIT</a></p>

**Who does the dishes tonight?** Send `Rotate 18:00 Do the dishes`. Elay reminds the first person until they tap **Done**. Tomorrow is the next person's turn. Tap the old button again and the turn stays put.

![English Telegram examples showing a rotating chore, a shared shopping list and a purchase changing category](docs/preview.png)

*These examples use the bot's real responses and buttons in an illustrated layout with fictional data.*

**Try it in your terminal without an account.** For everyday use, create a bot in [Telegram's BotFather](https://t.me/BotFather). One person runs Elay on a computer or server. Everyone else just uses Telegram.

| Offline demo | Your household |
| --- | --- |
| Python 3.10+ and the standard library | One Python process and one private Telegram topic |
| Fictional people and an in-memory database | Invited members and a local SQLite file |
| No token or network connection | Outbound polling, no public server port |

## Try it offline

On macOS or Linux with Python 3.10+ and time zone data, open the extracted project directory in a terminal. Or clone it first.

```sh
git clone https://github.com/Shushania/elay-home.git
cd elay-home
sh start.sh try
```

Type these four lines one at a time in the demo. You can also enter the number of a button.

```text
Rotate 18:00 Do the dishes
Done 1
/switch
My tasks
```

You should see Sam's next shift. Try `Buy apples, bread` or `Expense cafe 350`. Type `/quit` to discard the session. For an automated tour, run `sh start.sh demo`. Both modes use an in-memory database, skip third-party packages and never contact Telegram. The interactive demo simulates buttons locally. It does not schedule real notifications.

## Choose your features

Want only a grocery list? Enter `2` at setup, or open **⚙ Features** from the menu, tap **Clear**, **Shopping list**, then **Save**. Use `/menu` to refresh older keyboards. You can try this with `/features` as Robin in the offline demo.

| Setup number | Feature | Default |
| --- | --- | --- |
| 1 | Tasks & rotations | On |
| 2 | Shopping list | On |
| 3 | Meals & basket | On |
| 4 | Expenses | On |
| 5 | Birthdays & gifts | On |
| 6 | First foods | Off |
| 7 | Morning digest | On |
| 8 | Ideas & issues | Off |

Enter numbers separated by commas, such as `1,2,7` for chores, shopping and a morning digest. Press Enter to keep the defaults. Existing households keep their original features when upgrading.

**Compare grocery prices with delivery.** The optional [Packwise project](https://github.com/Shushania/packwise-prices) adds `/price` when Shopping list is enabled. Try two fictional stores offline or connect an authorized local price export. [Connect Packwise in Elay Home](docs/packwise.md).

Enable **Ideas & issues** to keep a shared inbox on your own host. Send `Idea Add prices` or `Issue Small buttons`, then open **Ideas** to start work or resolve an item with a note. You can reopen it from the archive. Elay never submits these records to the project.

The first account in the setup list can change the selection for everyone with `/features`. Other members can see the saved selection. **Defaults** restores the original choices in the editor. Tap **Save** to apply or **Cancel** to discard. Keep at least one section besides the digest.

Turning a section off hides its menu and help, blocks its commands and old buttons, and stops its reminders. Records stay on the host. A change closes unfinished forms. The digest shows only enabled tasks, shopping and an active first-foods plan. With none of these, it stays silent. Task and birthday reminders work independently of the digest. With shopping off, you can still preview meal quantities.

### Optional first foods

Enable **First foods** to get an empty shared planner. Add each day with **Add day** or a message such as `Food day Pear, Oats`. Tap **Start plan** when ready. The current day stays in place until you change it. **Pause** keeps it out of the digest.

**Tried** marks a food in the shared log. Finishing a day never adds a mark. **Hold** flags the same food name on future days and skips it when you add the next seven planned days to the shopping list. Matching ignores capitalization but cannot infer ingredients or synonyms. Existing shopping items stay on the list. Use **Food log** to clear a mistaken mark. Keep personal and medical details out of the topic.

## Set up Telegram

1. **Create your own bot.** Open [@BotFather](https://t.me/BotFather) in Telegram, send `/newbot`, then choose a display name and a unique username ending in `bot`. Keep the token private. Use a fresh bot with no webhook or other poller. You can set [Elay's portrait](docs/elay.png) with `/setuserpic`.
2. **Save the token on the host.** Open `~/secrets.env` in a private editor outside this repository. Add one line with the name `ELAY_HOME_BOT_TOKEN`, an equals sign and the token. Preserve existing lines. Restrict access to your account with `chmod 600 ~/secrets.env`. Keep this file out of Git, chats, screenshots and command history.
3. **Make a private group.** Add the new bot and only the people you want to share all records with. Enable Topics, create a dedicated topic outside General and give the bot minimal administrator rights for [membership checks](https://core.telegram.org/bots/api#getchatmember). A [Telegram bot with admin rights](https://core.telegram.org/bots/faq#what-messages-will-my-bot-get) can receive updates from other topics. Use a dedicated group. Elay filters by group, topic and invited user IDs.
4. **Run one command** from this directory. The first live start creates a local virtual environment and installs the pinned dependencies. Python needs `venv` and pip. On Debian or Ubuntu you may need the `python3-venv` package.

```sh
sh start.sh
```

5. **Answer the questions on the host.** Enter unique first names separated by commas, starting with the person who will manage features. Pick your time zone and [choose features](#choose-your-features). If you select expenses, you can also set monthly category limits. Names are visible to everyone in the group.
6. **Pair each account.** Elay prints one command per name, for example `/join1@YourBot` and `/join2@YourBot`. Each person sends their own command in the same topic within five minutes. Use the actual commands from the terminal. Verify the group, topic and people locally before typing `yes`. The app saves the IDs for you. Pairing sends no messages to Telegram.
7. **Open the menu.** Send `/menu` in that topic. Check the selected sections and try `/help`. Check that the bot stays silent in a different topic.

Keep the process running. Use Ctrl+C to stop and `sh start.sh` to resume. The morning digest runs once between 07:00 and noon in the chosen zone. While the host sleeps or loses connectivity, reminders can arrive late or be missed. For Linux, see [automatic restart with systemd](docs/maintainers.md#run-on-linux).

## Invite someone later

There is no fixed two-person limit. Chores rotate in the order you entered the names. The bot checks every account before sharing records, so this works best for small, trusted groups.

1. Stop Elay. A new member will be able to read and change existing household records. Invite them to the private group only if you are comfortable with that.
2. Run `sh start.sh invite` on the host. Enter just the new names. Each newcomer sends their numbered command in the original topic within five minutes.
3. Match each account to its name on the host and type `yes` to confirm. Restart with `sh start.sh`.

Joining the Telegram group alone does not enroll anyone. A membership mismatch pauses shared replies. This release supports adding members only. See [security and privacy](SECURITY.md) before changing the group.

## What can we do together?

| Send in English mode | What happens |
| --- | --- |
| `Task Sam tomorrow 11:00 Collect parcel` | Sam gets the task. Use **Assign** to hand it over. |
| `Task me daily 09:00 Water plants` | Reminders continue until done. Add `until YYYY-MM-DD` for a last day. |
| `Rotate 18:00 Do the dishes` | The sender goes first. **Done** hands off tomorrow's turn. `Stop 2` ends turn #2 and the series. |
| `Buy bread, apples` → `Bought bread` | Everyone sees the same checklist. Repeated items are skipped. |
| `Meals` → `Basket` | Preview seven sample lunches. Tap guest days to change servings. Confirm before adding pack estimates to the list. |
| `Expense cafe 350` → `Summary` | See category totals in RUB and warnings at 90% of a configured limit. Use **Change category** or `Undo expense 1`. |
| `Expenses 250 cafe 600 taxi` | Save two separate entries and see their combined total. Edit either category independently. |
| `Birthday Alex 07.06` | Save June 7. Elay reminds you about gifts 14, 7 and 3 days ahead. `Gift 1 bought` keeps the birthday. |

Task lists and reminders group chores by person, with **Shared** at the end. Dates and repeat schedules appear under each task. When every reminder on the page has the same time, Elay shows it once at the top. The **Done** and **Assign** buttons follow the list in order and use the same task numbers.

Elay mentions each assigned person once per task list, assignment, handoff or reminder using their current Telegram handle when available. Shared tasks stay quiet. A blank morning digest is skipped for the day. A single shopping item is enough for a digest.

**Shopping list** starts with every item selected across all pages. Uncheck anything you missed, then tap **Bought**. **Clear selection** is useful when you only bought one item. The first person to change a selection controls that card. Anyone else can open a fresh list. New additions stay open. The shopper can undo their purchase for 30 minutes. Older single-item buttons continue to work.

Use **Summary → Spending review**, `My spending` or `Last month` for household and payer views. All members can see these in the selected topic. Elay checks the same days in the previous three months and uses whole months for closed periods. It skips missing values. Suggestions require positive totals in two prior periods, purchases on different days, and an increase of at least 20% and 500 RUB over the median. Eligible categories are dining, groceries, leisure and gifts. After a new expense, configured 90% and 100% limit notices appear at most once per threshold and category each month.

Use **Reply** on a prompt for the new task, shopping or expense buttons. A draft belongs to its creator for 15 minutes. Everyone in the group can see everything in the topic. Use the actual item numbers in your chat. Enter task dates as YYYY-MM-DD and birthday and optional expense dates as day.month. The sample meal plan is fixed. Prices and spending are manual. Elay never pays, orders groceries or connects to a bank.

### Add groceries from a message

Send `Buy bread, tea` or put each product on its own line after `Buy`. Decimal commas stay in amounts like `milk 1,5 l`. Elay attaches a weight such as `about 500 g` to the product before it on the same line. **Add items** shows a preview, as do messages with five or more items or more than 80 characters of shopping text. Tap **Edit list** to replace the draft or **Save items** to add it. Only the sender can approve their draft.

With [Packwise connected](docs/packwise.md), send `/price eggs 20 pcs, chicken 2 kg` to compare a single delivery with a split order. Only the text after `/price` goes to the local helper. Your saved shopping list stays unchanged.

### Log several expenses at once

Start with `Expense` or `Expenses`, or tap **Log expense** and reply to the prompt. Send up to ten entries. On one line, put each amount first. On separate lines you can also put the name first.

```text
Expenses
electricity 415,25
water bill 560.50
```

Elay puts both bills in **Home** and shows a total of 975.75 RUB. Leave the total out of your message. To backdate the entire list, put a date like `07.06.2025` before the first item. Elay treats a leading `DD.MM` as a date, so use a comma or add `RUB` for amounts that look like dates. If one item fails validation, the entire list stays unsaved. Correct the list and send it again. Sending the same list in a new message after a successful save creates new entries.

## What stays on the host?

Household records and settings live under `~/.elay-home/`. They are unencrypted. Messages also live in Telegram. Read [the security boundaries](SECURITY.md) before entering personal data. This is an early self-hosted release with simulated Telegram tests. Use a dedicated test group for your first run.

## Explore the code

| Folder | What lives there |
| --- | --- |
| [Household](elay_home/household/) | Chores, turn order, shopping, meals, birthdays, expenses and first foods |
| [Chat](elay_home/chat/) | English commands, interactive cards and drafts |
| [Telegram](elay_home/telegram/) | Access checks, message delivery and reminders |
| [Examples](examples/) | A fictional household and executable conversations |
| [Tests](tests/) | Offline tests, including replayed updates and failed sends |

[Follow a tap on Done through the code](docs/architecture.md) or run `sh start.sh check` locally.

## Small by design

- Commands, reminders and arithmetic run in Python and SQLite. The bot makes zero model calls. No AI account, model keys or usage analytics are required.
- [uv](https://github.com/astral-sh/uv) speeds up dependency installation when already available. The launcher falls back to pip. Both use the same pinned versions.
- [RTK](https://github.com/rtk-ai/rtk) shortens test output when installed. `sh start.sh check` uses it only for that command, with telemetry disabled. The fallback runs Python's test suite directly. [Ruff](https://docs.astral.sh/ruff/) handles formatting and lint checks during development.
- [Developer notes](docs/maintainers.md) cover the safety checks and optional tooling. [llms.txt](llms.txt) links the code guide and [executable examples](examples/scenarios.json) for coding assistants.

We took inspiration from [Donetick](https://github.com/donetick/donetick) for rotating chores, [Mealie](https://github.com/mealie-recipes/mealie) for meal planning, [Grocy](https://github.com/grocy/grocy) for trying sample data, [Family Task Organizer](https://github.com/mansimane/family-task-organizer) for household assignments and [GroceriesBot](https://github.com/nvalis/GroceriesBot) for Telegram shopping buttons.

**Did Elay save you a reminder?** Star the repository to find it again. For feedback, open an issue with one fictional message, what you expected and what Elay did. Keep personal details and chat exports out of issues.
