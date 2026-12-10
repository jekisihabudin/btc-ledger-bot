# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/jekisihabudin/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/jekisihabudin/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

Entry for the make.fun bounty "BTC Ledger: Trade 3 Assets, Keep the Most BTC": a paper-trading bot that starts with 1 BTC, trades ETH, SOL and RAY against BTC on 15-minute candles, and is scored on the BTC it keeps times one minus its worst drawdown.

## How it works

`main.py` is a single Python program (standard library only, no network, no randomness). It speaks the `agent-fun/btc-ledger/v1` line protocol: one candle JSON object per line on stdin, one decision JSON object per line on stdout.

- **Entry:** buy 33% of total holdings on a 24-candle breakout (+0.50%) or a sharp 1-hour momentum jump (+1.20%), confirmed by the 24-candle trend.
- **Exit:** sell everything on an ATR trailing stop (1.25x the mean 14-candle range), with a 12-hour cooldown before re-entering the same asset.
- **Safety:** the bot mirrors the ledger's balances and pending fills exactly, trades rarely (7 trades on the 288-step practice window), and sits in BTC when there is no trend.

Full write-up in `STRATEGY.md`. Backtest on the kit's practice window (2026-12-01..04): score **1.0558 BTC**, final 1.0767 BTC, worst drawdown 1.95% (kit momentum baseline: 0.6209).

## Run it

```sh
python3 main.py
```

Feed it candle lines on stdin, one JSON object per line:

```json
{"asset":"ETH","t":1796084100000,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
```

and read one decision per line on stdout:

```json
{"action":"hold"}
{"action":"buy","pct":33}
{"action":"sell","pct":100}
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards</sub>
