# Compare grocery prices with Packwise

[Packwise](https://github.com/Shushania/packwise-prices) is a separate project. Elay Home works without it. The optional helper compares two stores, including minimum orders, delivery thresholds and fees. The included catalogue has fictional prices. Real store data requires an authorized operator export. Replies are in Russian and the demo accepts English aliases.

## Try it without Telegram

From the parent directory of your existing `elay-home` checkout, clone the second project next to it. Inspect the checkout before enabling it. Both projects use Python 3.10+.

```sh
git clone https://github.com/Shushania/packwise-prices.git
cd packwise-prices
python3 -B -m unittest -q
python3 -B -m packwise --demo ask
cd ../elay-home
ELAY_PACKWISE_DIR="$(cd ../packwise-prices && pwd)" ELAY_PACKWISE_CATALOG=demo sh start.sh try
```

With **Shopping list** on, enter this line at the prompt.

```text
/price Молоко 2,5% 2 л, Яйца 20 шт., Творог 1 кг, Куриное филе 2 кг
```

Look for **ДЕМО**, a delivered total of **1,731 RUB** across two stores and a one-store total of **1,736 RUB**. Try `/price eggs 20 pcs` or `/price /items`. Enter `/quit` to exit. You can also paste one product per line in Telegram.

## Enable it on a paired host

1. Review the [security notes](../SECURITY.md) and the [Packwise catalogue format](https://github.com/Shushania/packwise-prices/blob/main/CONTRIBUTING.md#catalogue). Protect the checkout against changes by other accounts. This is executable Python code running as the same OS user.
2. Keep the approved price file outside both checkouts. Use one delivery zone, standard prices and verified tariffs. Update the file atomically before expiry. Validate it from the Packwise directory with `python3 -m packwise --catalog /absolute/path/prices.json check`.
3. Stop the previous Elay process. In your Elay directory, set two non-secret options for the launcher. Replace the sample paths with absolute paths on the host.

```sh
ELAY_PACKWISE_DIR=/opt/packwise-prices ELAY_PACKWISE_CATALOG=/opt/prices/latest.json sh start.sh
```

For systemd set the same two variables in the service environment and restart the existing service. For a labelled demo use `demo` as the catalogue value. Neither option changes household settings. No additional poller or Packwise bot token is required for this integration. The [standalone bot](https://github.com/Shushania/packwise-prices#run-a-separate-telegram-bot) uses its own Telegram identity.

## What crosses the boundary?

Only the query after `/price` and protocol version 1 travel over standard input to `bridge.py`. Elay supplies the catalogue mode and optional file path as fixed process arguments. It never exports the saved list, chat ID, token, history or SQLite connection. Results appear in the household topic. Normal topic, member, bot mention and Shopping list checks apply. No purchase, expense or list edit occurs.

## Troubleshooting and removal

- **Packwise is off** means one of the two variables was omitted. If Shopping list is disabled, enable it with `/features` first.
- **Packwise is unavailable** means the path, adapter response or process failed, including a three-second timeout. Test the standalone command and check both absolute paths.
- **Каталог недоступен или устарел** means the operator export cannot be used. Fix the file or refresh its observations. Demo prices never replace expired prices.
- To disconnect, remove both variables and restart Elay. No migration or database cleanup is needed.
