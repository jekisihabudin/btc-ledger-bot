# STRATEGY.md — BTC Ledger bot

Entry for make.fun's "BTC Ledger: Trade 3 Assets, Keep the Most BTC" bounty.
The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY against
BTC on 15-minute candles, paying a 0.3% fee per trade. The score is the final
BTC times one minus the worst drawdown, so the whole design optimises for
**gains with shallow drawdowns**: small positions, fast exits, and no trading
at all when there is no trend.

## How it decides

One program, `main.py` (Python 3, standard library only, no randomness, no
network, no clock). It reads one candle line per asset per step on stdin
(ETH, SOL, RAY, in that order) and answers each line with exactly one
decision before the next line arrives. Each asset is traded independently.

**Entry — buy 33% of total holdings when either trigger fires:**

1. **Breakout:** the close clears the highest close of the previous 24
   candles (6 hours) by at least 0.50%.
2. **Momentum:** the close is at least 1.20% above the close 4 candles
   (1 hour) ago — this catches a rally in its first hour, before the
   breakout confirms it.

Both triggers are gated by the **trend filter**: the close must also be at
or above its close 24 candles ago, so the bot never buys a dead-cat bounce
inside a downtrend. No entry is allowed during the first 24 closes
(warmup), during the 48 steps (12 hours) after an exit on the same asset
(cooldown), or when all three assets are already held.

**Exit — sell the whole position (100%) when the trailing stop is hit:**

The stop trails the highest close since entry at a distance of 1.25x the
mean 14-candle high-low range (ATR), ratcheted up as the peak rises. A
position that runs keeps its stop safely below the market; a reversal of
about one-and-a-half average ranges closes it. There is no take-profit and
no time exit: winners are left to run while the stop protects them.

**Bookkeeping:** the bot mirrors the ledger exactly — BTC balance,
positions, and orders pending their fill at the next candle's open with the
0.3% fee — so its size math (percent of total holdings) and its balance
match the replay. A buy is only sent when its spend fits the BTC balance
less the buys still waiting to fill.

## Why this shape

* The fee is 0.3% per trade and a fill lands at the next open, so a trade
  needs a real edge: the bot trades rarely (7 trades in the 288-step
  practice window) and only on confirmed moves.
* The score multiplies the final BTC by (1 − worst drawdown), so one deep
  drawdown costs more than a missed rally: positions are capped at 33% of
  holdings each, stops are always on, and the bot sits in BTC through chop
  and downtrends instead of churning.
* Everything is deterministic — the same candles always give the same
  decisions, so the entry's two grading runs agree.

## Backtest (kit practice window, 2026-12-01..04, 288 steps)

Local replay of the house harness (`ledger.ts` arithmetic, exact integers):

| entry | score (BTC) | final (BTC) | worst drawdown | trades |
|---|---:|---:|---:|---:|
| this bot | **1.0558** | 1.0767 | 1.95% | 7 |
| buy-and-hold 33% each | 1.0544 | 1.0809 | 2.45% | 3 |
| momentum baseline (kit) | 0.6209 | 0.7880 | 21.20% | 440 |
| hold (no trades) | 1.0000 | 1.0000 | 0.00% | 0 |

Stress tests on the same window: first half (flat/choppy) 0.9936, second
half (rally) 1.0566, and a mirror-image declining market 0.9627 — the bot
protects capital when the market falls instead of riding it down.

## Run it

```sh
python3 main.py
```

It reads candle lines on stdin and writes one decision line per line on
stdout. See `README.md` for the line protocol.
