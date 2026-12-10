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
mean 10-candle high-low range (ATR), ratcheted up as the peak rises. A
position that runs keeps its stop safely below the market; a reversal of
about one-and-a-half average ranges closes it. There is no take-profit and
no time exit: winners are left to run while the stop protects them.

**Revision 2026-12-10 — ATR lookback 14 → 10 candles.** The stop now adapts
to the current volatility regime faster (10 candles = 2.5 hours instead of
3.5). On the practice window this changes nothing observable — the same 7
trades, the same score 1.0558 — because no exit there turns on the lookback.
On the mirror-image down market (the stress test where the bot is weakest)
it improves the score 0.9627 → 0.9716: the 14-candle stop whipsawed RAY out
two steps after entry and churned into a second losing entry, while the
10-candle stop rode through that dip. ATR lookbacks 8, 9 and 10 all give the
same practice score and the same stress score (≈0.971), so 10 is the middle
of a plateau, not a knife-edge fit; 11–13 actually score worse on the
practice window (1.0499, an extra churned trade).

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
half (rally) 1.0566, and a mirror-image declining market 0.9716 (was 0.9627
before the ATR revision) — the bot protects capital when the market falls
instead of riding it down.

## What was tried and rejected (2026-12-10 revision sweep)

No tested change raises the practice-window score above 1.0558 — it is
pinned by the three final-rally positions (RAY +9.9%, ETH +6.7%, SOL +6.9%
at the close), and every alternative either leaves them untouched or
degrades them. Findings, so the next sweep does not redo them:

* **Momentum threshold 1.20% → 1.50%/1.80%:** the one losing trade (RAY,
  momentum-only, −1.06%) is filtered, but the bot re-enters later at a worse
  price; score 1.0551 / 1.0475. A 2-candle confirmation filter does the same
  (1.0499). The loser is not net-harmful.
* **Trend-strength filter:** cannot separate the loser (24-candle trend
  +0.27%) from the biggest winner (RAY final rally, trend +0.12%).
* **Bigger size on breakout-confirmed entries (40–50%):** breaks the funding
  math — 3 × 33% = 99% of equity is the structural maximum for three
  positions; a bigger first entries starve the third position (score
  1.0435–1.0501, 6 trades). Buy 40–50% overall is worse for the same reason.
* **Pyramid add while holding:** no spare BTC to fund it when fully invested
  (15% add never fires; 20–25% fires once and hurts: 1.0534 / 1.0528).
* **Smaller momentum-only size (20–25%):** 1.0467 / 1.0502. Buy 30%: 1.0507.
* **ATR multiplier 1.00–3.00x:** 1.25x is best on the practice window; 1.00x
  churns (9 trades, 1.0432). 1.30–1.60x keep the practice score but improve
  the stress window less than the ATR-lookback change (0.9687–0.9708), and
  combining the two changes makes the stress window worse again (0.9525).
* **Breakout band 0 / 0.25%:** far worse (1.0210 / 0.9787, 10–18 trades).
  Band 1.00% keeps the practice score but helps the stress window less
  (0.9653). Breakout lookback 12/48: no gain.
* **Cooldown 0/12/24:** more churn, stress window collapses (0.9238–0.9280).
  Cooldown 96 keeps the stress window but costs practice score (1.0529).
* **Warmup 48/72:** costs practice score (1.0499 / 1.0463) — skipping the
  early trades does not help.
* **EMA exit (alone or with the stop):** 1.0227 / 1.0265 — exits the rally
  winners early.

## Run it

```sh
python3 main.py
```

It reads candle lines on stdin and writes one decision line per line on
stdout. See `README.md` for the line protocol.
