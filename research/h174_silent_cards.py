# -*- coding: utf-8 -*-
"""h174_silent_cards -- H174's reader: do the six silent BTC/ETH cards say anything about the next 4 and 24 hours?
READ ONLY. PAPER ONLY. The rule is research/HYPOTHESES.md, "## H174. The silent cards"; nothing is decided here.
`news` is read under "## H175": the same rule, counted only from the close at which its score was fixed (NEWS_FROM).

For every card it prints "recorded N days, due on DATE". The registered numbers (rank correlation, p-value, halves,
hit rate) are computed and printed ONLY for a card that has reached its minimum and has not been read yet. A read is
made once: after it, its date and outcome go into READS below and its numbers into HYPOTHESES.md, and from then on
this script prints only the date of the second read (twice the minimum, half the line), if the card gets one.

It writes nothing. Readings of the source cards come from the engine's own features(), so engine15 must be importable:

    ssh <box> 'cd /data/mind15 && nice -n 19 /data/venv/bin/python -B -' < research/h174_silent_cards.py
    py -3 -X utf8 research/h174_silent_cards.py --data-dir <copy>/data          (live_*.csv, *_15m.csv, sources/)

Choices the registration left open, fixed here before the first read: the rows of 5 to 10 Nov 2026 that were filled
in from the forecast ledger are not graded ("as written at the step"); with an odd number of days the middle day
belongs to the second half; a read takes every graded day up to the run; the line is 0.05 / 12 = 0.004167 itself.
"""
import argparse
import os
import sys
import time

sys.dont_write_bytecode = True                              # run on the box it must not leave a __pycache__ in /data

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

COINS = ("BTCUSDT", "ETHUSDT")
BAR, HOUR, DAY = 900000, 3600000, 86400000                  # ms
HORIZONS = (("4h", 4 * HOUR), ("24h", 24 * HOUR))
LIVE_FROM = int(pd.Timestamp("2026-11-10 13:00", tz="UTC").timestamp() * 1000)   # first row the live step wrote (bar open)
NEWS_FROM = int(pd.Timestamp("2026-12-13 00:00", tz="UTC").timestamp() * 1000)   # H175: the first close graded since the tag fix
DRAWS, SEED = 10000, 174
TESTS = 12
LINE = 0.05 / TESTS                                         # 0.0042
# card -> (reading, minimum days, gets a second read at twice the minimum)
CARDS = {"book": ("ob_imb_2", 90, True), "candle_forecast": ("kr_ret_1h_raw", 90, True),
         "lsratio": ("ls_global_24h", 90, True), "liq": ("lq_4h", 60, True),
         "etf": ("etf_1d", 250, False), "news": ("news_score", 90, True)}
# reads already made (their numbers are in research/HYPOTHESES.md, "H174 results"): card -> (date, passed at a horizon)
READS = {"etf": ("2026-12-12", False)}


# ------------------------------------------------------------------ the statistic
def ranks(x):
    """Average ranks (ties share their mean rank)."""
    _u, inv, cnt = np.unique(x, return_inverse=True, return_counts=True)
    last = np.cumsum(cnt)
    return (last - (cnt - 1) / 2.0)[inv]


def spearman(x, y):
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        return np.nan
    a, b = ranks(x[ok]), ranks(y[ok])
    a, b = a - a.mean(), b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else np.nan


def card_r(x, y):
    """x, y: (days, slots, coins). -> (R = the mean of the coins' rank correlations, [each coin's])."""
    per = [spearman(x[:, :, c].ravel(), y[:, :, c].ravel()) for c in range(x.shape[2])]
    return float(np.mean(per)), per


def p_value(x, y, draws=DRAWS, seed=SEED):
    """Two-sided: whole UTC days of returns are shuffled against the readings, the same shuffle for both coins and
    every observation keeping its hour slot. p = (1 + draws with |R*| >= |R|) / (draws + 1)."""
    r = abs(card_r(x, y)[0])
    if not np.isfinite(r):
        return 1.0
    rng, hits = np.random.default_rng(seed), 0
    for _ in range(draws):
        s = abs(card_r(x, y[rng.permutation(len(y))])[0])
        hits += not s < r - 1e-12                           # a draw that cannot be computed counts against the card
    return (1 + hits) / (draws + 1.0)


def passes(p, first, second, line=LINE):
    """The registered line: p below it AND the same sign in both halves of the days."""
    return bool(p < line and first * second > 0)


def table(reading, closes, h_ms, now_ms):
    """reading: {coin: {observed close ms: value}}, closes: {coin: Series close-time ms -> price}.
    -> (days, x, y) over the days with at least one graded observation. y holds the return of every slot of those days
    that has one (a shuffled day brings its whole day); x only the graded readings."""
    obs, slots = {}, sorted({t % DAY for c in reading for t in reading[c]})
    for c in COINS:
        s = pd.Series(reading.get(c, {}), dtype=float)
        s = s[np.isfinite(s.values)]
        a, b = (closes[c].reindex(np.asarray(s.index, dtype="int64") + k).values for k in (BAR, BAR + h_ms))
        done = np.asarray(s.index, dtype="int64") + BAR + h_ms <= now_ms
        ok = np.isfinite(a) & np.isfinite(b) & done
        obs[c] = dict(zip((int(t) for t in s.index[ok]), s.values[ok]))
    days = sorted({t // DAY for c in COINS for t in obs[c]})
    x = np.full((len(days), len(slots), len(COINS)), np.nan)
    y = np.full(x.shape, np.nan)
    for k, c in enumerate(COINS):
        t = np.asarray(days, dtype="int64")[:, None] * DAY + np.asarray(slots, dtype="int64")[None, :]
        a, b = (closes[c].reindex((t + j).ravel()).values.reshape(t.shape) for j in (BAR, BAR + h_ms))
        y[:, :, k] = np.where(t + BAR + h_ms <= now_ms, np.log(b / a), np.nan)
        x[:, :, k] = np.reshape([obs[c].get(int(v), np.nan) for v in t.ravel()], t.shape)
    return days, x, y


def grade(days, x, y, line=LINE, draws=DRAWS):
    r, per = card_r(x, y)
    half = len(days) // 2
    r1, r2 = card_r(x[:half], y[:half])[0], card_r(x[half:], y[half:])[0]
    p = p_value(x, y, draws)
    g = np.isfinite(x) & np.isfinite(y)
    xs, ys = x[g], y[g]
    said = (xs != 0) & (ys != 0)
    return {"days": len(days), "first": day_text(days[0]), "last": day_text(days[-1]), "obs": int(g.sum()),
            "R": r, "per_coin": per, "halves": (r1, r2), "p": p, "passed": passes(p, r1, r2, line),
            "above_zero": float((xs > 0).mean()), "sign_match": float((np.sign(xs) == np.sign(ys))[said].mean()),
            "up_moves": float((ys > 0).mean())}


# ------------------------------------------------------------------ what is due
def day_text(d):
    return time.strftime("%Y-%m-%d", time.gmtime(int(d) * 86400))


def graded_days(card, tables):
    """The card's independent days: days with a graded 24h observation on either coin; for etf on EACH coin."""
    days, x, _y = tables["24h"]
    if card == "etf":
        return int(min(np.isfinite(x[:, :, k]).any(axis=1).sum() for k in range(len(COINS)))) if len(days) else 0
    return len(days)


def due_date(card, n, need, days, now_ms):
    """A day's 24h observation is graded a quarter of an hour into the next day. `liq` speaks on event days only: its
    date is the pace so far carried on, an estimate."""
    today = now_ms // DAY
    if card != "liq":
        return day_text((days[-1] if len(days) else today) + (need - n) + 1)
    if not n:
        return "a date not known yet (no event day so far)"
    return "about %s at the pace so far (%d event days in %d days)" % (
        day_text(today + int(np.ceil((need - n) * (today - days[0] + 1) / float(n)))), n, today - days[0] + 1)


def report(card, reading, closes, now_ms, reads=None, draws=DRAWS):
    """reading: {"4h": {coin: {ms: value}}, "24h": ...}. -> (lines to print, {horizon: result} or None)."""
    reads = READS if reads is None else reads
    name, need, second = CARDS[card]
    tables = dict((h, table(reading[h], closes, ms, now_ms)) for h, ms in HORIZONS)
    n, days, line, which = graded_days(card, tables), tables["24h"][0], LINE, "the read"
    if card in reads:
        done, passed = reads[card]
        if passed or not second:
            return ["%s: recorded %d days, read on %s (%s); no further read is registered" % (
                card, n, done, "passed" if passed else "not passed")], None
        need, line, which = 2 * need, LINE / 2, "the second and last read"
    if n < need:
        return ["%s: recorded %d days, due on %s%s" % (card, n, due_date(card, n, need, days, now_ms),
                                                      " (second read)" if card in reads else "")], None
    out, res = ["%s: recorded %d days, DUE: %s of `%s`, line p < %.4f and the same sign in both halves" % (
        card, n, which, name, line)], {}
    for h, _ms in HORIZONS:
        g = res[h] = grade(*tables[h], line=line, draws=draws)
        out.append("  %-3s %s on %d days (%s to %s): R %+.3f, p %.4f, halves %+.3f / %+.3f" % (
            h, "PASSED H174's line" if g["passed"] else "not passed", g["days"], g["first"], g["last"], g["R"], g["p"],
            g["halves"][0], g["halves"][1]))
        out.append("      beside: BTC %+.3f, ETH %+.3f; %d observations; reading above zero %.1f%%; its sign matched the "
                   "move %.1f%%; up moves %.1f%%" % (g["per_coin"][0], g["per_coin"][1], g["obs"], 100 * g["above_zero"],
                                                     100 * g["sign_match"], 100 * g["up_moves"]))
    out.append("  Read once: write these lines into HYPOTHESES.md (H174 results) and the date into READS.")
    return out, res


# ------------------------------------------------------------------ the readings, as the engine holds them
def marks(lo_ms, hi_ms, step, at=0):
    """Observed closes lo..hi that stand `at` ms past a multiple of `step`."""
    first = (lo_ms - at + step - 1) // step * step + at
    return np.arange(first, hi_ms + 1, step, dtype="int64")


def pick(series, t):
    """series keyed by bar OPEN ms -> {observed close: value} at the closes t."""
    return dict(zip((int(v) for v in t), series.reindex(t - BAR).values.astype(float)))


def nonzero(d):
    return dict((t, v) for t, v in d.items() if v != 0.0)


def live_readings(data_dir, coin, opens, now_ms):
    """The live cards: data/live_<coin>.csv as the step wrote it, on the bars' rows; the 1h forecast carried forward at
    most 3 closes (evidence.build)."""
    f = pd.read_csv(os.path.join(data_dir, "live_%s.csv" % coin.lower())).set_index("ts_ms")
    f = f[f.index >= LIVE_FROM].reindex(opens[opens >= LIVE_FROM])
    f["kr_ret_1h_raw"] = f["kr_ret_1h_raw"].ffill(limit=3)
    t4, t24 = marks(LIVE_FROM, now_ms, 4 * HOUR), marks(LIVE_FROM, now_ms, DAY)
    since = lambda card, t: t[t >= (NEWS_FROM if card == "news" else LIVE_FROM)]   # noqa: E731
    return dict((card, {"4h": pick(f[CARDS[card][0]], since(card, t4)), "24h": pick(f[CARDS[card][0]], since(card, t24))})
                for card in ("book", "candle_forecast", "news"))


def source_readings(data_dir, coin, bars, now_ms):
    """The source cards: the modules' own features() (their known-at rules); 0.0 is "no read"."""
    from engine15.sources import derivs, market
    src = os.path.join(data_dir, "sources")
    lo = int(derivs.load_source("lsratio", coin, src)["ts_ms"].min())
    t4, t24 = marks(lo, now_ms, 4 * HOUR), marks(lo, now_ms, DAY)
    index = lambda t: pd.to_datetime(t - BAR, unit="ms", utc=True)   # noqa: E731
    f = derivs.features(index(t4), coin, src_dir=src, bars=bars[coin])
    bad = dict((k, v) for k, v in f.attrs["errors"].items() if k in ("lsratio", "liq"))
    f.index = t4 - BAR
    ls, lq = f["ls_global_24h"], f["lq_4h"]
    day_sum = dict((int(t), float(sum(lq.get(t - k * 4 * HOUR - BAR, 0.0) for k in range(6)))) for t in t24)
    # a flow day D first counts at the 12:00 UTC close of D + 1: one observation per reported trading day
    flow = market.load_daily(market.etf_path(market.ETF_KEY[coin], src), market.ETF_COLS)["net_musd"].dropna()
    t12 = np.asarray(flow.index, dtype="int64") + market.ETF_LAG_MS
    t12 = t12[t12 <= now_ms]
    e = market.features(index(t12), coin, src_dir=src, bars=bars)["etf_1d"]
    bad.update((k, v) for k, v in market.LAST_ERRORS.items() if k == "etf")
    if bad:
        raise RuntimeError("%s: %s" % (coin, bad))
    e.index = t12 - BAR
    etf = nonzero(pick(e, t12))
    return {"lsratio": {"4h": nonzero(pick(ls, t4)), "24h": nonzero(pick(ls, t24))},
            "liq": {"4h": nonzero(pick(lq, t4)), "24h": nonzero(day_sum)}, "etf": {"4h": etf, "24h": etf}}


def load(data_dir, now_ms):
    """-> ({card: {horizon: {coin: {ms: value}}}}, {coin: Series close-time ms -> close})."""
    bars, closes, got = {}, {}, {}
    for c in COINS:
        b = pd.read_csv(os.path.join(data_dir, "%s_15m.csv" % c.lower()), usecols=["ts_ms", "close"])
        b = b[b["ts_ms"] + BAR <= now_ms].drop_duplicates("ts_ms", keep="last")
        closes[c] = pd.Series(b["close"].values.astype(float), index=b["ts_ms"].values.astype("int64") + BAR)
        bars[c] = pd.DataFrame({"close": b["close"].values.astype(float)}, index=pd.to_datetime(b["ts_ms"].values, unit="ms", utc=True))
    for c in COINS:
        per = dict(live_readings(data_dir, c, closes[c].index.values - BAR, now_ms), **source_readings(data_dir, c, bars, now_ms))
        for card in per:
            for h in per[card]:
                got.setdefault(card, {}).setdefault(h, {})[c] = per[card][h]
    return got, closes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", default="data", help="the engine's data folder, or a copy of it")
    ap.add_argument("--now", default=None, help="UTC 'YYYY-mm-dd HH:MM' (default: the clock)")
    a = ap.parse_args(argv)
    here = globals().get("__file__")                        # absent when piped in: then the current folder is the project
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(here))) if here and os.path.exists(here) else os.getcwd())
    now_ms = int(pd.Timestamp(a.now, tz="UTC").timestamp() * 1000) if a.now else int(time.time() * 1000)
    got, closes = load(a.data_dir, now_ms)
    print("h174_silent_cards: paper only, read only; %s UTC. Days are independent UTC days with a graded 24h observation."
          % time.strftime("%Y-%m-%d %H:%M", time.gmtime(now_ms / 1000)))
    for card in CARDS:
        print("\n".join(report(card, got[card], closes, now_ms)[0]))


if __name__ == "__main__":
    main()
