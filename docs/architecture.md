# How Elay Home works

One Python process serves one household. Its two entry points use the same commands and the same SQLite operations. The offline demo creates a fresh database in memory. The live bot opens the paired household on disk and polls Telegram.

```mermaid
flowchart TD
    TG[Telegram topic] --> Guard[Check group, topic, member and button]
    Guard --> Router[Chat commands]
    Demo[Offline demo] --> Router
    Router --> Home[Household rules]
    Home --> DB[(SQLite)]
    Router --> Cards[Text and buttons]
    Cards --> Demo
    Cards --> TG
    Timer[Reminder check] --> Home
    Timer --> Check[Verify membership before delivery]
    Check --> TG
```

## Where to make a change

| Goal | Start here | Check |
| --- | --- | --- |
| Add a command or button | [Command routing](../elay_home/chat/commands.py) and [cards](../elay_home/chat/cards.py) | [Conversation tests](../tests/test_english.py) |
| Change the next person's turn | [Tasks](../elay_home/household/tasks.py) | [Repeated clicks and delivery](../tests/test_delivery.py) |
| Change a category or a pack size | [Expenses](../elay_home/household/expenses.py) or [basket](../elay_home/household/basket.py) | [Offline examples](../examples/scenarios.json) |
| Add an invitation step | [Local setup](../elay_home/setup.py) and [household binding](../elay_home/storage.py) | [Setup tests](../tests/test_setup.py) |
| Add a feature | [Options](../elay_home/settings.py), [routing](../elay_home/chat/commands.py), [cards](../elay_home/chat/cards.py) and [reminders](../elay_home/telegram/reminders.py) | [Feature tests](../tests/test_features.py) |
| Change access checks | [Topic and membership checks](../elay_home/telegram/access.py) and [dispatch](../elay_home/telegram/dispatch.py) | [Isolation tests](../tests/test_home.py) |

## How does a household choose features?

Setup writes initial feature keys to the local settings file. On first open, SQLite takes that selection or the legacy defaults. From then on the SQLite `features` key is authoritative across restarts and invitations. The account in slot 1 can save a new set through a user-bound `/features` draft. A changed set invalidates pending drafts in the same transaction. All shared records remain available when a section is re-enabled.

Keep new options out of `DEFAULT_FEATURES` until an explicit migration is intended. Filter the home menu, help, text, callbacks, reminders and digest. Check both features before allowing one to write to another. The optional [first-foods planner](../elay_home/household/feeding.py) also versions shared buttons to prevent a repeated tap from advancing two days.

## What happens if two people tap Done?

Text and button commands both call the same completion function. Each turn has its own ID. The update closes an open row only when its ID matches and its previous status is open. If nothing changed, the function exits. For a rotating chore, the winner of that update creates tomorrow's turn for the next person. An old button still points to the closed ID.

Member order matters. New invitations append to the existing order. Reordering it would change who owns an existing turn. [Storage](../elay_home/storage.py) rejects that change.

## What happens after a lost connection?

The polling loop stores its offset in the same SQLite transaction as the update. The ledger validates the entire expense list before inserting any rows. The first item keeps the original chat and message ID reference. Further items append their position. Replaying the same message skips the entire list, even if an item has since been cancelled. Sending the same words in a new message creates a new list.

[Reminders](../elay_home/telegram/reminders.py) check group membership before delivery and mark a reminder sent only after Telegram accepts the send. SQLite and the Telegram API cannot commit together. A lost acknowledgement can cause a repeat notification. The tests exercise failures using a [fake Telegram transport](../tests/support.py).

## Boundaries for contributors

Keep Telegram requests and credentials out of household rules. Keep SQL out of the chat interface. Call the shared commands from both the demo and the live dispatcher. Run `sh start.sh check` and `sh start.sh demo` before changing the examples. See the [security notes](../SECURITY.md) for what a private group can and cannot protect.
