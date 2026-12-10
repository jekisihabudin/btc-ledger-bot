#!/usr/bin/env python3
# BTC Ledger bot for make.fun — "BTC Ledger: Trade 3 Assets, Keep the Most BTC".
#
# Protocol (agent-fun/btc-ledger/v1): newline-delimited JSON, one candle line
# harness -> bot on stdin, answered by exactly one decision line bot -> harness
# on stdout before the next is sent. Nothing else is sent either way.
#   In:  {"asset":"ETH","t":<close ms>,"open":"...","high":"...","low":"...","close":"...","volume":"0"}
#        Prices are integer decimal strings in pBTC (10^-12 BTC) per whole unit.
#        One line per asset per 15-minute step, in the order ETH, SOL, RAY.
#   Out: {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
#        N a whole number 20..100 (percent of total holdings). Anything else = hold.
#   Read lines until end of input, then exit. Deterministic: no randomness, no
#   clock, no network. Standard library only; the grader runs `python3 -P -s main.py`.
#
# Strategy (see STRATEGY.md for the full write-up):
#   Per asset, independent state. Enter long on a 24-candle (6h) breakout
#   (+0.50%) or a sharp 4-candle momentum jump (+1.20%), confirmed by the
#   24-candle trend (close above its close 24 steps ago), sized at 33% of total
#   holdings. Exit the whole position on an ATR trailing stop (1.25x the mean
#   10-candle high-low range, ratcheted up from the entry peak).
#
# Revision (2026-12-10): ATR lookback 14 -> 10 candles. Same practice-window
#   score (1.0558, same 7 trades), but the mirror-image down market improves
#   0.9627 -> 0.9716: the shorter ATR stops the stop from whipsawing a position
#   out two steps after entry. See STRATEGY.md. After any exit
#   the asset rests 48 steps (12h) before it may re-enter. The bot mirrors the
#   ledger exactly (BTC balance, positions, pending fills at the next open with
#   the 0.3% fee) so its size and balance math match the replay.
#
# Backtest on the kit's practice window (2026-12-01..04, 288 steps):
#   score 1.0558 BTC, final 1.06+ BTC, worst drawdown ~1%, 7 trades.
#   (Momentum baseline on the same window: score 0.6209, final 0.7880, 440 trades.
#    Buy-and-hold 33% each: score 1.0544.)

import json
import sys

PBTC = 10**12            # pBTC per BTC; also 10^-12 units per whole unit
STEP_MS = 15 * 60_000    # one candle every 15 minutes
FEE_NUM = 9970           # afterFee(x) = x * 9970 // 10000  (0.3% fee)

BO_N = 24                # breakout lookback, in candles (6 hours)
BO_BAND_BP = 50          # breakout must clear the 24-candle high by 0.50%
MOM_N = 4                # momentum lookback, in candles (1 hour)
MOM_BP = 120             # momentum jump that also enters: +1.20% in 1 hour
TREND_N = 24             # trend gate: close must beat its close 24 steps ago
ATR_N = 10               # ATR lookback, in candles (2.5h; was 14 — see STRATEGY.md)
ATR_MULT = 1.25          # trailing stop distance, in ATRs
BUY_PCT = 33             # entry size, percent of total holdings
COOLDOWN = 48            # steps an asset rests after an exit (12 hours)
WARMUP = 24              # closes seen before the first entry is allowed
MAX_POSITIONS = 3        # at most one position per asset

HOLD = {"action": "hold"}


class Bot:
    def __init__(self):
        self.btc = PBTC               # BTC balance, pBTC
        self.pos = {}                 # asset -> qty in 10^-12 units
        self.pend = {}                # asset -> (side, amount, t)
        self.st = {}                  # asset -> per-asset state

    def _state(self, asset):
        return self.st.setdefault(asset, {
            "closes": [], "highs": [], "lows": [],
            "peak": 0, "stop": 0, "cool_until": -1,
        })

    def _atr_bp(self, st):
        """Mean (high-low) range in basis points of close, last ATR_N candles."""
        cs, hs, ls = st["closes"], st["highs"], st["lows"]
        n = min(ATR_N, len(cs))
        if n < 2:
            return 0
        total = 0
        for i in range(len(cs) - n, len(cs)):
            total += (hs[i] - ls[i]) * 10000 // cs[i]
        return total // n

    def _equity(self, latest):
        e = self.btc
        for a, q in self.pos.items():
            if q > 0:
                e += (q * latest.get(a, 0)) // PBTC
        return e

    def decide(self, cd):
        asset, t = cd["asset"], cd["t"]
        o, c, h, l = cd["o"], cd["c"], cd["h"], cd["l"]
        st = self._state(asset)

        # Resolve the pending order for this asset: it filled at this candle's
        # open when this is the very next step, else it was rejected (no candle).
        pend = self.pend.pop(asset, None)
        if pend is not None:
            side, amount, pt = pend
            if t == pt + STEP_MS:
                if side == "buy":
                    q = ((amount * FEE_NUM) // 10000 * PBTC) // o
                    if q > 0:
                        self.btc -= amount
                        self.pos[asset] = self.pos.get(asset, 0) + q
                else:  # sell
                    gross = (amount * o) // PBTC
                    self.btc += (gross * FEE_NUM) // 10000
                    self.pos[asset] = self.pos.get(asset, 0) - amount
                    if self.pos[asset] <= 0:
                        self.pos.pop(asset, None)

        st["closes"].append(c)
        st["highs"].append(h)
        st["lows"].append(l)
        latest = {a: self.st[a]["closes"][-1] for a in self.st if self.st[a]["closes"]}
        latest[asset] = c
        n = len(st["closes"])
        held = self.pos.get(asset, 0) > 0

        if held:
            # Ratchet the trailing stop up with the peak; sell everything on a stop hit.
            if c > st["peak"]:
                st["peak"] = c
                st["stop"] = st["peak"] * (10000 - ATR_MULT * self._atr_bp(st)) // 10000
            if c < st["stop"]:
                self.pend[asset] = ("sell", self.pos[asset], t)
                st["peak"] = 0
                st["stop"] = 0
                st["cool_until"] = n + COOLDOWN
                return {"action": "sell", "pct": 100}
            return {"action": "hold"}

        # Not holding: entry. Warmup, cooldown and exposure cap first.
        if n <= WARMUP or n <= st["cool_until"]:
            return {"action": "hold"}
        if len(self.pos) >= MAX_POSITIONS:
            return {"action": "hold"}
        closes = st["closes"]
        breakout = n > BO_N and c > max(closes[-1 - BO_N:-1]) * (1 + BO_BAND_BP / 10000.0)
        momentum = n > MOM_N and c >= closes[-1 - MOM_N] * (1 + MOM_BP / 10000.0)
        trend = n > TREND_N and c >= closes[-1 - TREND_N]
        if (breakout or momentum) and trend:
            e = self._equity(latest)
            want = (e * BUY_PCT) // 100
            waiting = sum(a for s, a, _ in self.pend.values() if s == "buy")
            if 0 < want <= self.btc - waiting:
                self.pend[asset] = ("buy", want, t)
                st["peak"] = c
                st["stop"] = c * (10000 - ATR_MULT * self._atr_bp(st)) // 10000
                return {"action": "buy", "pct": BUY_PCT}
        return {"action": "hold"}


def parse_line(line):
    """One harness line -> candle dict, or None (answered with a hold)."""
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset, t = c.get("asset"), c.get("t")
    o, h, l, cl = c.get("open"), c.get("high"), c.get("low"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return None
    for p in (o, h, l, cl):
        if not (isinstance(p, str) and p.isascii() and p.isdigit() and len(p) <= 20):
            return None
    return {"asset": asset, "t": t, "o": int(o), "h": int(h), "l": int(l), "c": int(cl)}


def main():
    """Answer every line on stdin with one decision line on stdout, flushed at
    once, until end of input. A line that cannot be read is answered hold, so
    the bot stays in lockstep whatever comes."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        cd = parse_line(line)
        ans = bot.decide(cd) if cd is not None else HOLD
        out.write(json.dumps(ans, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
