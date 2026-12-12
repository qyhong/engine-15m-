# -*- coding: utf-8 -*-
"""The forward reads registered on 9 and 10 Dec 2026: H153 to H165, H167 and H168 (research/HYPOTHESES.md), one section
each, and H172 (12 Dec 2026). READ ONLY, paper only. The models are research/h152_read.py and research/forward_reads.py.

    py -3 research/forward_reads_h153.py [--only H154,H155] [--live-dir DIR] [--state FILE] [--journal DIR]
                                         [--root REPO] [--now "YYYY-MM-DD HH:MM"]
    on the box:  cd /data/mind15 && nice -n 19 /data/venv/bin/python - [--only H154] < research/forward_reads_h153.py

While a read is not due its section prints one line, "not due (N of M), about DATE at this pace", and nothing else: no
result, no comparison, no range. Once due it prints the registered numbers and the registered verdict word. Where a
number the registration asks for is recorded nowhere it prints "cannot be read: <reason>". It never invents a rule.

Conventions, the same in every section:
- A trade closed in parts counts once (reports.per_entry: same entry time and side).
- Where the registration says "at the first daily check after" a count is reached, the read is FROZEN at the first
  00:00 UTC after the count was reached: trades closed later do not count, so running this late gives the same answer.
- The journal's "time" is the bar's CLOSE. The deciding close of an entry is the last journal line at or before the
  entry bar's open, one line earlier on the markets with a one-bar fill delay (CFG["fill_delay"]).
- The line numbers in QUOTES are those of HYPOTHESES.md on 12 Dec 2026.
H160's draws are not run here: research/h160_placebo_forward.py does that, on its dates. H164 Part A needs the history
quantiles on file before the forward wallet is walked: research/out/h164_wallet_bands.json (--write-h164-bands made it).

Standard library only for the counts and the simple reads; numpy, pandas and engine15 are imported by the sections that
need them. Nothing here is, or can become, a proven edge.
"""
import argparse
import csv
import gzip
import io
import json
import math
import os
import re
import sys
import time
from bisect import bisect_right
from datetime import datetime, timezone

DAY, BAR = 86400000, 900000
CRYPTO, METALS = ("BTCUSDT", "ETHUSDT"), ("XAUUSD", "XAGUSD")
MARKETS = ("BTCUSDT", "ETHUSDT", "XAUUSD", "XAGUSD", "USDJPY", "SPX", "WTI", "BRENT")
GROUP_OF = {"BTCUSDT": "crypto", "ETHUSDT": "crypto", "XAUUSD": "metals", "XAGUSD": "metals", "USDJPY": "fx",
            "SPX": "index", "WTI": "energy", "BRENT": "energy"}
FX_PAIRS = ("EURUSD", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD")
FILL_DELAY = {"XAUUSD": 1, "XAGUSD": 1, "WTI": 1, "BRENT": 1}        # CFG["fill_delay"]
ENGINE_COST = {"XAUUSD": 0.0002, "XAGUSD": 0.0003}                   # "the engine's (0.02% gold, 0.03% silver)", 9549
Z90, NEED = 1.645, 30


def ms(text):
    """UTC milliseconds of "YYYY-MM-DD[ HH:MM]"."""
    d = datetime.strptime(text, "%Y-%m-%d %H:%M" if len(text) > 10 else "%Y-%m-%d")
    return int(d.replace(tzinfo=timezone.utc).timestamp() * 1000)


def utc(t, n=16):
    return "-" if t is None else datetime.fromtimestamp(t / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")[:n]


def day_of(t):
    return utc(t, 10)


def midnight_after(t):
    return (int(t) // DAY + 1) * DAY


REGISTERED = ms("2026-12-09 13:07")                                  # the headings of H153 to H165

# What each section rests on: (the line in HYPOTHESES.md on 12 Dec 2026, words of that line). Printed with every read
# that is due; the test checks that the words still stand in their block.
QUOTES = {
    "H153": [(9326, "if the window holds at least **1,000 graded strong calls**"),
             (9331, "**\"Not luck forward, so far\"** only if all four hold")],
    "H154": [(9358, "At the first daily check after BOTH copies have **30 closed trades**"),
             (9367, "the low end of the range is above zero AND ON's worst fall of marked equity")],
    "H155": [(9392, "AND ON has had at least **20 decisions blocked by the band**"),
             (9404, "only if the worst fall of the sized series is at")],
    "H156": [(9441, "At the first daily check after BOTH minds have **30 closed trades** from NO CAP's first bar"),
             (9446, "Per UTC day, d = CAP's summed R on trades closed")],
    "H157": [(9477, "Once, on **24 May 2027**, if each of the two books has at least **30 closed BTC and ETH trades**"),
             (9481, "only if BOTH: (1) BTC and ETH mean weekly d above zero with")],
    "H158": [(9515, "Read per coin at **30 closed joined longs**"),
             (9526, "if none holds, **\"no long rule shown to hold forward\"**")],
    "H159": [(9556, "with at least **30 closed"), (9558, "Fewer on **9 Dec 2027**: \"too few to read\"")],
    "H160": [(9597, "has **300 closed trades entered"), (9603, "so the bar is 0.05 / 7 = **0.0071**")],
    "H161": [(9628, "when the sum lies between H87's 5% and 95% quantiles of the 12-month sum"),
             (9633, "(300 closed `b_targets` trades, about 22 Mar 2027), BTC+ETH needing at least 100"),
             (9640, "Read **3 Jan 2028**")],
    "H162": [(9664, "Read **17 May 2027**"),
             (9665, "when each of the two pairs that is measurable has |M1| at or above 0.70")],
    "H163": [(9688, "Read at **100 closed"), (9699, "when at least 8 readable cells of 10"),
             (9707, "Read at **30 episodes**")],
    "H164": [(9728, "Read **1 Jun 2027** (six whole calendar months)"),
             (9738, "Any day the fall from the best point exceeds **25.0R**"),
             (9740, "the year's worst fall and summed R beside H148's bands")],
    "H165": [(9783, "at 60 closed trades.** The first server"), (9791, "means 30 CLOSED followable trades**")],
    "H167": [(9886, "Nothing is read before 30 closed trades of that pair")],
    "H168": [(9947, "Descriptive until 360 graded calls pooled (60 a pair) or 10 Jun 2027")],
    "H172": [(10493, 'No verdict before BOTH `m_dial_trail` and `m_centred_trail` have 30 closed trades from the'),
             (10496, 'the 90% range of the mean daily d (mean +/- 1.645 x sd / sqrt(n)): "the dial is ahead"')]}


# =====================================================================================
# the statistics (engine15/reports.py's, unrounded)
# =====================================================================================
T90 = {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895, 8: 1.860, 9: 1.833, 10: 1.812, 11: 1.796,
       12: 1.782, 13: 1.771, 14: 1.761, 15: 1.753, 16: 1.746, 17: 1.740, 18: 1.734, 19: 1.729, 20: 1.725, 21: 1.721,
       22: 1.717, 23: 1.714, 24: 1.711, 25: 1.708, 26: 1.706, 27: 1.703, 28: 1.701, 29: 1.699, 30: 1.697, 40: 1.684,
       60: 1.671, 120: 1.658}


def mean_range(x):
    """(mean, low, high): the scoreboard's 90% range (reports._stats). Low and high are None under two values."""
    n = len(x)
    if not n:
        return None, None, None
    m = sum(x) / float(n)
    if n < 2:
        return m, None, None
    half = Z90 * math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1)) / math.sqrt(n)
    return m, m - half, m + half


def day_range(pairs):
    """(mean, low, high) with UTC days as clusters (reports.by_day), from [(value, day)]."""
    n = len(pairs)
    if not n:
        return None, None, None
    m = sum(v for v, _d in pairs) / float(n)
    sums = {}
    for v, d in pairs:
        sums[d] = sums.get(d, 0.0) + (v - m)
    g = len(sums)
    if g < 2:
        return m, None, None
    t = Z90 if g - 1 > 120 else T90[max(k for k in T90 if k <= g - 1)]
    half = t * math.sqrt(g / (g - 1.0) * sum(v * v for v in sums.values())) / n
    return m, m - half, m + half


def verdict_word(n, lo, hi):
    """reports._stats' word."""
    if n < NEED:
        return "too few trades to judge (%d of %d)" % (n, NEED)
    return "ahead" if lo is not None and lo > 0 else "behind" if hi is not None and hi < 0 else "undecided"


def fall_r(rows):
    """h126.fall_r: the worst fall of the summed R in exit order (zero or negative), from [(t_out, r)]."""
    cum = peak = worst = 0.0
    for _t, r in sorted(rows, key=lambda x: x[0]):
        cum += r
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return worst


def quantile(x, q):
    """Linear interpolation, as numpy and pandas do by default."""
    v = sorted(x)
    p = (len(v) - 1) * q
    i = int(math.floor(p))
    return v[i] if i + 1 >= len(v) else v[i] + (v[i + 1] - v[i]) * (p - i)


def sum_r(trs):
    return sum(t["r"] for t in trs)


def rng_text(lo, hi, f="%+.2f", unit=""):
    return "-" if lo is None else (f + "%s to " + f + "%s") % (lo, unit, hi, unit)


# =====================================================================================
# the inputs
# =====================================================================================
def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def per_entry(rows):
    """CSV rows -> one record per entry (reports.per_entry: rows with the same entry time and side are one trade)."""
    out, at = [], {}
    for r in rows:
        k = (r["t_in"], r["side"])
        if k not in at:
            at[k] = len(out)
            out.append(dict(r))
            continue
        o = out[at[k]]
        for c in ("pnl", "fees", "qty", "r"):
            o[c] = None if o[c] is None or r[c] is None else o[c] + r[c]
        if r["t_out"] >= o["t_out"]:
            o["t_out"], o["p_out"], o["why_out"] = r["t_out"], r["p_out"], r["why_out"]
    return out


_ASSET = re.compile(r'"asset": "(\w+)"')
_TIME = re.compile(r'"time": "(\d{4}-\d\d-\d\d \d\d:\d\d)')
_FIELDS = (("edge", re.compile(r'"edge_pts": (-?[\d.]+)')), ("bias", re.compile(r'"htf_bias": (-?\d+)')),
           ("tide", re.compile(r'"tide": (-?[\d.]+(?:e-?\d+)?)')), ("band", re.compile(r'"near_support": (true|false)')))
_DAYFILE = re.compile(r"^(\d{4}-\d\d-\d\d)\.jsonl(\.gz)?$")


def day_files(folder, start=None, end=None):
    """[(day, path)], oldest first; a plain file wins over a packed one (engine15/journal_files.day_files)."""
    got = {}
    for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        m = _DAYFILE.match(n)
        if m and (start is None or m.group(1) >= start) and (end is None or m.group(1) <= end):
            got.setdefault(m.group(1), os.path.join(folder, n))
    return sorted(got.items())


def open_day(path):
    return gzip.open(path, "rt", encoding="utf-8") if path.endswith(".gz") else io.open(path, encoding="utf-8")


class Src(object):
    """Where everything is read from. Nothing is ever written."""

    def __init__(self, root, live_dir=None, state=None, journal=None, now=None, members=None, signals=None,
                 fx_state=None, bands=None):
        def at(*p):
            return os.path.join(root, *p)
        self.root = root
        self.live_dir = live_dir or at("out", "live")
        self.state_path = state or at("data", "shadow_state.json")
        self.journal_dir = journal or at("journal")
        self.members_path = members or at("data", "telegram_state.json")
        self.signals_path = signals or at("data", "signals_log.jsonl")
        self.fx_state_path = fx_state or at("data", "fx_majors_state.json")
        self.bands_path = bands or at("research", "out", "h164_wallet_bands.json")
        self.now = int(time.time() * 1000) if now is None else int(now)
        self._trades, self._state, self._journal, self._bars = {}, None, None, {}

    # ---- files
    @staticmethod
    def json(path):
        if not os.path.exists(path):
            return None
        with io.open(path, encoding="utf-8") as fh:
            return json.load(fh)

    @property
    def state(self):
        if self._state is None:
            self._state = self.json(self.state_path) or {}
        return self._state

    def csv_trades(self, path, asset):
        if path not in self._trades:
            rows = []
            if os.path.exists(path):
                with io.open(path, encoding="utf-8", newline="") as fh:
                    for r in csv.DictReader(fh):
                        rec = {"asset": asset, "side": int(float(r["side"])), "why_out": r.get("why_out") or "",
                               "t_in": int(float(r["t_in_ms"])) if r.get("t_in_ms") else ms(r["time_in"][:16]),
                               "t_out": int(float(r["t_out_ms"])) if r.get("t_out_ms") else ms(r["time_out"][:16])}
                        for k, c in (("p_in", "p_in"), ("p_out", "p_out"), ("stop0", "stop0"), ("r", "r_mult"),
                                     ("pnl", "pnl_usd"), ("fees", "fees_usd"), ("risk", "risk_usd"), ("qty", "qty"),
                                     ("target_1", "target_1"), ("equity", "equity")):
                            rec[k] = _f(r.get(c))
                        rec["equity_before"] = None if None in (rec["equity"], rec["pnl"]) else rec["equity"] - rec["pnl"]
                        rows.append(rec)
            self._trades[path] = sorted(per_entry(rows), key=lambda t: t["t_in"])
        return [t for t in self._trades[path] if t["t_out"] < self.now]

    def trades(self, book, assets=MARKETS):
        """The closed trades of a shadow book, one per entry, market by market."""
        return [t for a in assets for t in
                self.csv_trades(os.path.join(self.live_dir, "shadow_trades_%s_%s.csv" % (book, a)), a)]

    def book(self, book, asset):
        return ((self.state.get("books") or {}).get(book) or {}).get(asset) or {}

    def first_bar(self, book, asset):
        """The open time of the book's first live bar on this market, or None."""
        t = (((self.state.get("late_starts") or {}).get(book) or {}).get(asset) or {}).get("ms")
        if t is None and book == "b_targets":                        # it started with the groups
            t = ((self.state.get("groups") or {}).get(GROUP_OF[asset]) or {}).get("started_ms")
        return None if t is None else int(t)

    # ---- the journal: what the engine knew at each close
    def _scan(self):
        if self._journal is None:
            J = {}
            for _d, path in day_files(self.journal_dir, "2026-11-10", day_of(self.now)):
                with open_day(path) as fh:
                    for line in fh:
                        a, t = _ASSET.search(line[:300]), _TIME.search(line[:300])
                        if not a or not t:
                            continue
                        rec = {}
                        for k, rx in _FIELDS:
                            m = rx.search(line)
                            rec[k] = None if not m else (m.group(1) == "true" if k == "band" else float(m.group(1)))
                        J.setdefault(a.group(1), {})[ms(t.group(1))] = rec
            self._journal = dict((a, (sorted(v), v)) for a, v in J.items())
        return self._journal

    def lines(self, asset):
        """[(close time, {"edge", "bias", "tide", "band"})] of one market, oldest first."""
        ts, v = self._scan().get(asset, ([], {}))
        return [(t, v[t]) for t in ts if t <= self.now]

    def deciding(self, asset, t_in):
        """The journal's record of the close that decided an entry at the bar opening at t_in, or None when that line is
        missing. BTC and ETH never shut, so their line must sit exactly on the close; the others may have been shut."""
        ts, v = self._scan().get(asset, ([], {}))
        k = bisect_right(ts, t_in) - 1 - FILL_DELAY.get(asset, 0)
        if k < 0 or (asset in CRYPTO and ts[k] != t_in) or t_in - ts[k] > 4 * DAY:
            return None
        return v[ts[k]]

    # ---- bars (pandas and the engine's own loader)
    def imports(self):
        for p in (os.path.join(self.root, "research", "queue"), os.path.join(self.root, "research"), self.root):
            if p not in sys.path:
                sys.path.insert(0, p)

    def bars(self, asset):
        """engine15.data.load: the stored 15-minute bars that had closed by now."""
        self.imports()
        import pandas as pd
        if asset not in self._bars:
            from engine15 import data
            self._bars[asset] = data.load(asset)
        df = self._bars[asset]
        return df[df.index <= pd.Timestamp(self.now - BAR, unit="ms", tz="UTC")]


def eta(n, need, start, now):
    """The day the count is reached at this pace."""
    if not n or now <= start:
        return "no date yet (none so far)"
    return "about %s at this pace" % day_of(min(now + int(max(0, need - n) * (now - start) / float(n)), ms("2099-01-01")))


def nth_close(trs, n):
    """When the n-th of these trades closed, or None."""
    t = sorted(x["t_out"] for x in trs)
    return t[n - 1] if len(t) >= n else None


def before(trs, cut):
    return [t for t in trs if t["t_out"] < cut]


def due_at(times, now, deadline=None):
    """The gate "at the first daily check after ...; on DEADLINE unmet: too few". times: when each condition was met
    (None = not yet). -> ("due", cut) | ("few", None) | ("wait", None)"""
    if all(t is not None for t in times):
        cut = midnight_after(max(times))
        if deadline is None or cut <= deadline:
            return ("due", cut) if now >= cut else ("wait", None)
    return ("few", None) if deadline is not None and now >= deadline else ("wait", None)


class Out(object):
    """One read: its status ("not due", "due", "too few to read", "cannot be read"), the verdict words, its lines."""

    def __init__(self, hid, title):
        self.hid, self.title, self.status, self.verdict, self.lines, self.num = hid, title, None, None, [], {}

    def say(self, text):
        self.lines.append(text)
        return self

    def not_due(self, count, when):
        self.status = "not due"
        return self.say("not due (%s), %s" % (count, when))

    def cannot(self, why):
        self.status, self.verdict = "cannot be read", None
        return self.say("cannot be read: " + why)

    def few(self, text, word="too few to read"):
        self.status, self.verdict = "too few to read", word
        return self.say("%s: %s" % (word, text))

    def result(self, verdict):
        self.status, self.verdict = "due", verdict
        return self.say("VERDICT: " + verdict)


# =====================================================================================
# H153
# =====================================================================================
def _p(x):
    return "-" if x is None else "%.2f%%" % x


def h153(src):
    o = Out("H153", "the live centred Lead's strong calls on BTC and ETH: usual weather, two parrots, shifted dates")
    w0, w1 = ms("2026-12-09"), ms("2027-06-08")
    if src.now < w1:
        o.not_due("day %d of 181 of the window" % max(0, (src.now - w0) // DAY), "read on 2027-06-08")
        if src.now >= ms("2027-03-08"):                              # the dated count-only look (9327)
            e = [r["edge"] for a in CRYPTO for t, r in src.lines(a) if t - BAR >= w0 and r["edge"] is not None]
            o.say("count only, no hit rate and no verdict: %d strong calls so far (%d up, %d down)" % (
                sum(abs(x) >= 5.0 for x in e), sum(x >= 5.0 for x in e), sum(x <= -5.0 for x in e)))
        return [o]
    src.imports()
    import numpy as np
    import pandas as pd
    from engine15 import data, indicators as ind, labels
    coins, missing = [], 0
    for a in CRYPTO:
        df = src.bars(a)
        df = df[df.index >= pd.Timestamp("2026-10-01", tz="UTC")]    # 1h ATR14 and the 30-day parrot settled by 9 Dec
        df = df.assign(atr=data.htf_on_15(df, "1h", ind.atr_wilder(data.resample(df, "1h"))).values)
        df = df[df.index < pd.Timestamp(w1, unit="ms", tz="UTC")]
        y, res = labels.triple_barrier(df["open"].values, df["high"].values, df["low"].values, 1.5 * df["atr"].values, 96)
        edges = dict((t - BAR, r["edge"]) for t, r in src.lines(a))
        tms = [int(x) for x in data.to_ms(df.index)]
        e = np.array([np.nan if t < w0 or edges.get(t) is None else edges[t] / 100.0 for t in tms])
        lo = int(np.searchsorted(tms, w0))
        missing += int(np.isnan(e[lo:]).sum())
        coins.append({"edge": e, "y": y, "res": res, "close": df["close"].values, "tms": tms, "lo": lo})
    if coins[0]["tms"] != coins[1]["tms"] or len(coins[0]["tms"]) - coins[0]["lo"] != 181 * 96:
        return [o.cannot("the stored 15-minute bars of BTC and ETH do not hold every session of the window; fetch them")]
    return [h153_verdict(o, coins, missing)]


def h153_verdict(o, coins, missing=0, draws=10000):
    """The four points on the pooled rows, with H150's own functions."""
    import numpy as np
    import h150_weather_score as h150
    n, lo = len(coins[0]["edge"]), coins[0]["lo"]
    R = [h150.rows_of(D, lo) for D in coins]
    pooled = dict((k, np.concatenate([r[k] for r in R])) for k in R[0])
    c = h150.cell(pooled, np.ones(len(pooled["strong"]), bool))
    if missing:
        o.say("sessions of the window with no Lead in the journal: %d (they are no calls)" % missing)
    if c["strong_calls"] < 1000:
        return o.few("%d graded strong calls of 1,000; the owner decides whether to extend" % c["strong_calls"])
    p = h150.date_shift(coins, lo, n, n, draws, seed=20261209153)["cells"]["all"]["p"]
    sided = c["up_calls"] < 100 or c["down_calls"] < 100
    pts = [(c["point1"] and not sided, "1. up calls right %s, usual up share %s (%d calls); down calls right %s, usual down "
            "share %s (%d calls)%s" % (_p(c["up_calls_right_pct"]), _p(c["usual_up_pct"]), c["up_calls"],
                                       _p(c["down_calls_right_pct"]), _p(c["usual_down_pct"]), c["down_calls"],
                                       "; one-sided window" if sided else "")),
           (c["point2"], "2. hit rate %s, the better parrot's %s (%s)" % (
               _p(c["lead_hit_pct"]), _p(c["better_parrot_pct"]), c["better_parrot"])),
           (c["point3"] and c["disagree_rows"] >= 200, "3. right %s where it disagrees with the 30-day parrot (%d rows, 200 "
            "needed)" % (_p(c["lead_right_when_disagree_pct"]), c["disagree_rows"])),
           (p <= 0.05, "4. against the date-shifted Lead p = %.4f (0.05 or less needed)" % p)]
    o.say("%d graded strong calls, both coins pooled" % c["strong_calls"])
    for ok, text in pts:
        o.say("  %s  %s" % ("holds" if ok else "FAILS", text))
    o.num = {"points": [bool(x[0]) for x in pts], "cell": c, "p": p}
    return o.result("Not luck forward, so far" if all(o.num["points"]) else "luck, or not shown, forward")


# =====================================================================================
# H154, H155, H156: the twins
# =====================================================================================
D9JUN = ms("2027-06-09")


def daily_d(on, off, key):
    """[d per UTC day]: ON's summed `key` on trades closed that day minus OFF's, over the days either closed a trade."""
    s = {}
    for trs, sg in ((on, 1.0), (off, -1.0)):
        for t in trs:
            s[day_of(t["t_out"])] = s.get(day_of(t["t_out"]), 0.0) + sg * t[key]
    return [s[d] for d in sorted(s)]


def apart_by_record(src, on, off, assets):
    """Whole UTC days the two main-book twins ended in different positions on at least one market (twin.days)."""
    days, today = set(), day_of(src.now)
    for a in assets:
        x, z = [(src.book(b, a).get("twin") or {}).get("days") or {} for b in (on, off)]
        days |= set(d for d in x if d in z and d < today and x[d][0] != z[d][0])
    return sorted(days)


def position_at(trs, opened, t):
    """The side held at the end of the bar opening at t, from closed trades and the open position."""
    for x in trs:
        if x["t_in"] <= t < x["t_out"]:
            return x["side"]
    return opened[1] if opened and opened[0] <= t else 0


def apart_by_trades(src, books, assets, starts):
    """The same for two minds, which keep no day record: rebuilt from their trades opened since the pair's start."""
    days = set()
    for a in assets:
        held = []
        for b in books:
            s = src.book(b, a)
            op = (int(s["t_in_ms"]), int(s["pos"])) if s.get("pos") and int(s.get("t_in_ms") or 0) >= starts[a] else None
            held.append(([t for t in src.trades(b, [a]) if t["t_in"] >= starts[a]], op))
        d = int(starts[a]) // DAY * DAY
        while d + DAY <= src.now:
            if len(set(position_at(trs, op, d + DAY - BAR) for trs, op in held)) > 1:
                days.add(day_of(d))
            d += DAY
    return sorted(days)


def twin_gate(src, on, off, apart, more=()):
    """30 closed on both sides and the 10th day apart (its day is over), with any further condition."""
    tenth = ms(apart[9]) + DAY - 1 if len(apart) >= 10 else None
    return due_at([nth_close(on, NEED), nth_close(off, NEED), tenth] + list(more), src.now, D9JUN)


def twin_counts(on, off, apart, extra=""):
    return "closed trades %d and %d of 30, days apart %d of 10%s" % (len(on), len(off), len(apart), extra)


def twin_when(src, on, off, start):
    return eta(min(len(on), len(off)), NEED, start, src.now) + ", 2027-06-09 at the latest"


def twin_words(d, unit, ahead, behind):
    m, lo, hi = mean_range(d)
    return ("mean daily d %+.2f%s over %d days, 90%% range %s" % (m, unit, len(d), rng_text(lo, hi, unit=unit)),
            ahead if lo is not None and lo > 0 else behind if hi is not None and hi < 0 else "no difference shown")


def twin_beside(o, pairs, assets, start, cut, unit, key):
    weeks = max((cut - start) / float(7 * DAY), 1e-9)
    o.say("beside, description only:")
    for a in assets:
        row = [(nm, [t for t in trs if t["asset"] == a]) for nm, trs in pairs]
        o.say("  %s: " % a + "; ".join("%s %d trades, %+.2f%s" % (nm, len(x), sum(t[key] for t in x), unit) for nm, x in row))
    o.say("  trades a week: " + ", ".join("%s %.1f" % (nm, len(trs) / weeks) for nm, trs in pairs))


def twin_flat_and_live(src, o, names, assets, start, cut):
    for b in names:
        tw = [src.book(b, a).get("twin") or {} for a in assets]
        s = sum(int(x.get("sessions") or 0) for x in tw)
        o.say("  %s: flat on %s of its sessions (its whole record)" % (
            b, "-" if not s else "%.0f%%" % (100.0 * sum(int(x.get("flat") or 0) for x in tw) / s)))
    live = [t for a in assets for t in src.csv_trades(os.path.join(src.live_dir, "trades_%s.csv" % a), a)
            if start <= t["t_out"] < cut]
    o.say("  the live main books over the same days: %d trades closed, net %+.2f$" % (len(live), sum(t["pnl"] for t in live)))


def stale_fall(src, book, assets, cut):
    """The worst fall of marked equity is one running number in the state: it is the read's own only while the state is
    from the read's day. -> a reason, or None."""
    at = max([int(src.book(book, a).get("mark_ms") or 0) for a in assets] or [0]) + BAR
    return None if cut - DAY <= at <= cut + DAY else (
        "the worst fall of marked equity is one running number (shadow_state.json twin_main), this state is of %s and the "
        "read is of %s: use the state of that day" % (utc(at), utc(cut)))


def h154(src):
    o = Out("H154", "gold and silver: the fast trend (t_main_live) against its twin without it (t_main_no_ft)")
    ON, OFF = "t_main_live", "t_main_no_ft"
    on, off = src.trades(ON, METALS), src.trades(OFF, METALS)
    start = min(src.first_bar(ON, a) or src.now for a in METALS)
    apart = apart_by_record(src, ON, OFF, METALS)
    st, cut = twin_gate(src, on, off, apart)
    if st == "wait":
        return [o.not_due(twin_counts(on, off, apart), twin_when(src, on, off, start))]
    if st == "few":
        return [o.few(twin_counts(on, off, apart) + " by 9 Jun 2027")]
    on, off = before(on, cut), before(off, cut)
    text, word = twin_words(daily_d(on, off, "pnl"), "$", "Ahead of its twin", "Behind its twin")
    o.say("read at %s UTC: %s" % (utc(cut), text))
    mem = src.state.get("twin_main") or {}
    f_on, f_off = [((mem.get(b) or {}).get("metals") or {}).get("worst_fall_pct") for b in (ON, OFF)]
    if word == "Ahead of its twin":                                  # the fall guard decides only here
        why = "the state holds no worst fall" if None in (f_on, f_off) else stale_fall(src, ON, METALS, cut)
        if why:
            return [o.cannot("the low end is above zero, so the verdict hangs on the fall guard, and " + why)]
        if round(f_off - f_on, 6) > 5.0:
            word = "no difference shown"
            o.say("the low end is above zero, but ON's worst fall is more than 5 points deeper: not ahead")
    if None not in (f_on, f_off):
        o.say("worst fall of marked equity, the two metals summed: ON %.2f%%, OFF %.2f%%" % (f_on, f_off))
    twin_beside(o, ((ON, on), (OFF, off)), METALS, start, cut, "$", "pnl")
    o.say("  in R: ON %+.2fR, OFF %+.2fR" % tuple(sum(t["r"] or 0.0 for t in x) for x in (on, off)))
    twin_flat_and_live(src, o, (ON, OFF), METALS, start, cut)
    return [o.result(word)]


def blocked(src, book):
    """(decisions the monthly band held back on BTC and ETH, the end of the day of the 20th when the engine keeps days).
    The engine keeps the running count only (twin.reasons); "reason_days" {word: {day: count}} is read if it ever does."""
    tw = [src.book(book, a).get("twin") or {} for a in CRYPTO]
    n, days = sum(int((x.get("reasons") or {}).get("near_monthly_support") or 0) for x in tw), {}
    for x in tw:
        for d, k in ((x.get("reason_days") or {}).get("near_monthly_support") or {}).items():
            days[d] = days.get(d, 0) + int(k)
    c = 0
    for d in sorted(days):
        c += days[d]
        if c >= 20:
            return n, ms(d) + DAY - 1
    return n, None


def size_rule(trs):
    """H155's F1: ON's closed trades as carried and restated at 1x, compounding left out on both sides (each trade from
    the same $10,000 a coin). -> (net sized, worst fall sized %, net at 1x, worst fall at 1x %), both coins from $20,000."""
    res = []
    for f in (lambda t: t["pnl"] * 10000.0 / t["equity_before"], lambda t: t["pnl"] * (10000.0 / t["p_in"]) / t["qty"]):
        eq = peak = 20000.0
        worst = 0.0
        for t in sorted(trs, key=lambda x: (x["t_out"], x["asset"])):
            eq += f(t)
            peak = max(peak, eq)
            worst = min(worst, (eq / peak - 1.0) * 100.0)
        res += [eq - 20000.0, worst]
    return tuple(res)


def h155(src):
    o = Out("H155", "BTC and ETH, F3: no shorts near a monthly average (t_main_live) against its twin (t_main_no_ms)")
    f1 = Out("H155", "F1: size by the stop, on the same live-rule trades")
    ON, OFF = "t_main_live", "t_main_no_ms"
    on, off = src.trades(ON, CRYPTO), src.trades(OFF, CRYPTO)
    start = min(src.first_bar(ON, a) or src.now for a in CRYPTO)
    apart = apart_by_record(src, ON, OFF, CRYPTO)
    nb, at = blocked(src, ON)
    st, cut = twin_gate(src, on, off, apart, [None if nb < 20 else at or 0])
    counts = twin_counts(on, off, apart, ", decisions the band held back %d of 20" % nb)
    if st == "wait":
        return [o.not_due(counts, twin_when(src, on, off, start)), f1.not_due("read at F3's moment", "see F3")]
    if st == "few":
        return [o.few(counts + " by 9 Jun 2027"), f1.few("F3's moment was not reached by 9 Jun 2027")]
    if at is None:                                                   # the day of the 20th held-back decision is not kept
        late = min(src.now // DAY * DAY, D9JUN)
        if late > cut:
            o.say("NOTE: the engine keeps no day for the band's 20th held-back decision (only the count, %d). The other "
                  "conditions were met by %s; this read is frozen at the last midnight, %s" % (nb, utc(cut), utc(late)))
            cut = late
    on, off = before(on, cut), before(off, cut)
    text, word = twin_words(daily_d(on, off, "pnl"), "$", "ahead of its twin", "behind its twin")
    o.say("read at %s UTC: %s" % (utc(cut), text))
    twin_beside(o, ((ON, on), (OFF, off)), CRYPTO, start, cut, "$", "pnl")
    band = [r["band"] for a in CRYPTO for t, r in src.lines(a) if start < t <= cut and r["band"] is not None]
    o.say("  held back by the band: %d; sessions inside the band (journal): %d of %d" % (nb, sum(band), len(band)))
    twin_flat_and_live(src, o, (ON, OFF), CRYPTO, start, cut)
    o.result(word)
    net, fall, net1, fall1 = size_rule(on)
    f1.num = {"net": net, "fall": fall, "net_1x": net1, "fall_1x": fall1}
    f1.say("%d trades: sized net %+.2f$, worst fall %.2f%%; at 1x net %+.2f$, worst fall %.2f%%" % (len(on), net, fall, net1, fall1))
    f1.result("size by the stop is better forward" if round(fall - fall1, 6) >= 5.0 and net > 0 else "not better forward")
    return [o, f1]


def h156(src):
    o = Out("H156", "BTC and ETH: the 40% trust cap (m_centred_trail) against no cap (m_nocap_trail), in R")
    CAP, NO = "m_centred_trail", "m_nocap_trail"
    starts = dict((a, src.first_bar(NO, a)) for a in CRYPTO)
    if None in starts.values():
        return [o.cannot("no first live bar of %s in the state (late_starts)" % NO)]
    cap, no = [[t for t in src.trades(b, CRYPTO) if t["t_in"] >= starts[t["asset"]]] for b in (CAP, NO)]
    apart = apart_by_trades(src, (CAP, NO), CRYPTO, starts)
    st, cut = twin_gate(src, cap, no, apart)
    if st == "wait":
        return [o.not_due(twin_counts(cap, no, apart), twin_when(src, cap, no, min(starts.values())))]
    if st == "few":
        ids = [[(t["asset"], t["t_in"], t["t_out"], t["side"]) for t in x] for x in (cap, no)]
        if ids[0] == ids[1] and not apart:
            return [o.few("the two books never differed by 9 Jun 2027", "the cap has not acted")]
        return [o.few(twin_counts(cap, no, apart) + " by 9 Jun 2027")]
    cap, no = before(cap, cut), before(no, cut)
    if any(t["r"] is None for t in cap + no):
        return [o.cannot("a closed trade without R in %s or %s" % (CAP, NO))]
    text, word = twin_words(daily_d(cap, no, "r"), "R", "The cap is ahead of no cap", "the cap is behind no cap")
    o.say("read at %s UTC: %s" % (utc(cut), text))
    twin_beside(o, ((CAP, cap), (NO, no)), CRYPTO, min(starts.values()), cut, "R", "r")
    for nm, side in (("long", 1), ("short", -1)):
        row = [(b, [t for t in trs if t["side"] == side]) for b, trs in ((CAP, cap), (NO, no))]
        o.say("  %s: " % nm + "; ".join("%s %d, %+.2fR" % (b, len(x), sum_r(x)) for b, x in row))
    rec = [src.book(NO, a).get("nocap") or {} for a in CRYPTO]
    s = sum(int(r.get("sessions") or 0) for r in rec)
    o.say("  sessions in which one card held more than 40%%: no cap %s; with the cap none, by its rule" % (
        "-" if not s else "%.0f%%" % (100.0 * sum(int(r.get("leader_above_cap") or 0) for r in rec) / s)))
    o.say("The cap's effect on the other six markets' main books stays untested.")
    return [o.result(word)]


# =====================================================================================
# H157
# =====================================================================================
W0, WEEKS = ms("2026-11-23"), 26


def weekly_d(rule, base):
    """26 weekly differences of summed R, by the week of the entry; a week without trades counts 0."""
    d = [0.0] * WEEKS
    for trs, sg in ((rule, 1.0), (base, -1.0)):
        for t in trs:
            d[(t["t_in"] - W0) // (7 * DAY)] += sg * t["r"]
    return d


def boot_p(d, seed=20261209157, draws=10000):
    """h72.boot_mean's draws. -> (p against "the mean is not above zero", the mirror)"""
    import numpy as np
    x = np.asarray(d, float)
    m = x[np.random.default_rng(seed).integers(0, len(x), (draws, len(x)))].mean(axis=1)
    return (1.0 + int((m <= 0).sum())) / (1.0 + draws), (1.0 + int((m >= 0).sum())) / (1.0 + draws)


def holm(ps):
    out, run = [0.0] * len(ps), 0.0
    for rank, i in enumerate(sorted(range(len(ps)), key=lambda k: ps[k])):
        run = max(run, min(1.0, ps[i] * (len(ps) - rank)))
        out[i] = run
    return out


def h157(src):
    outs = [Out("H157", "A: the 30-day filter (b_trend30) against b_targets, paired by week"),
            Out("H157", "B: the wait after a stop-out (b_wait_stop) against b_targets, paired by week")]
    read, end = ms("2027-05-24"), W0 + WEEKS * 7 * DAY

    def window(book):
        return [t for t in src.trades(book) if W0 <= t["t_in"] < end and t["t_out"] < read and t["r"] is not None]

    def coins(trs):
        return [t for t in trs if t["asset"] in CRYPTO]
    books = [window("b_trend30"), window("b_wait_stop")]
    n = [len(coins(b)) for b in books]
    if src.now < read:
        for o, k in zip(outs, n):
            o.not_due("%d of 30 closed BTC and ETH trades in the window" % k, "read once, on 2027-05-24")
        return outs
    if min(n) < NEED:
        return [o.few("closed BTC and ETH trades: b_trend30 %d, b_wait_stop %d; both need 30" % tuple(n)) for o in outs]
    base = window("b_targets")
    cells = []
    for b in books:
        d2, d8 = weekly_d(coins(b), coins(base)), weekly_d(b, base)
        cells.append((sum(d2) / WEEKS, sum(d8) / WEEKS) + boot_p(d2))
    for o, (m2, m8, p, mirror), ph, k in zip(outs, cells, holm([c[2] for c in cells]), n):
        o.num = {"mean_2": m2, "mean_8": m8, "p": p, "p_holm": ph, "p_mirror": mirror}
        o.say("%d trades; BTC and ETH mean weekly d %+.3fR, p %.4f, Holm %.4f, mirror %.4f; eight markets %+.3fR a week" % (
            k, m2, p, ph, mirror, m8))
        o.result("Holds forward" if m2 > 0 and ph < 0.05 and m8 >= 0 else
                 "Worse forward" if m2 < 0 and mirror < 0.05 else "not shown forward")
    return outs


# =====================================================================================
# H158
# =====================================================================================
D9DEC = ms("2027-12-09")


def h158_longs(src):
    """-> (closed longs on the live Lead, on the old Lead, live longs with no journal line at their opening)"""
    live, old, lost = [], [], 0
    for t in src.trades("b_trail_setups", CRYPTO):
        if t["side"] == 1 and t["t_in"] >= REGISTERED and t["r"] is not None:
            rec = src.deciding(t["asset"], t["t_in"])
            lead = None if rec is None else rec["edge"]
            lost += lead is None
            live.append({"asset": t["asset"], "t_in": t["t_in"], "t_out": t["t_out"], "r": t["r"], "lead": lead})
    for a in CRYPTO:
        for s in (src.book("m_old_lead_trail", a).get("mind") or {}).get("setups") or []:
            if s.get("side") == 1 and int(s.get("t_in_ms") or 0) >= REGISTERED and s.get("r") is not None \
                    and 0 < int(s.get("t_out_ms") or 0) < src.now:
                old.append({"asset": a, "t_in": int(s["t_in_ms"]), "t_out": int(s["t_out_ms"]), "r": float(s["r"]),
                            "lead": s.get("lead_pts")})
    return live, old, lost


def joined(setups, btc, eth):
    """The setups whose opening Lead is strictly above their coin's bar (the vault's rule)."""
    bar = {"BTCUSDT": btc, "ETHUSDT": eth}
    return [s for s in setups if s["lead"] is not None and s["lead"] > bar[s["asset"]]]


def h158(src):
    live, old, lost = h158_longs(src)
    outs, note = [], "" if not lost else "; %d longs have no journal line at their opening and can join no bar" % lost
    for coin, bar in (("BTCUSDT", 5.0), ("ETHUSDT", 3.0)):
        o = Out("H158", "H131 forward: %s longs opened above %.1f on the live Lead" % (coin[:3], bar))
        outs.append(o)
        mine = [s for s in live if s["asset"] == coin]
        jn = joined(mine, bar, bar)
        st, cut = due_at([nth_close(jn, NEED)], src.now, D9DEC)
        if st == "wait":
            o.not_due("%d of 30 closed joined longs%s" % (len(jn), note),
                      eta(len(jn), NEED, REGISTERED, src.now) + ", 2027-12-09 at the latest")
            continue
        if st == "few":
            o.few("%d closed joined longs of 30 by 9 Dec 2027%s" % (len(jn), note))
            continue
        mine, jn = before(mine, cut), before(jn, cut)
        o.num = {"joined": sum_r(jn), "all": sum_r(mine), "n": len(jn)}
        o.say("read at %s UTC: %d joined longs %+.2fR; every long of the coin over the same days %d, %+.2fR%s" % (
            utc(cut), len(jn), sum_r(jn), len(mine), sum_r(mine), note))
        o.say("described only, bars 0 to 8: " + ", ".join(
            "%d: %d, %+.1fR" % (b, len(joined(mine, b, b)), sum_r(joined(mine, b, b))) for b in range(9)))
        o.result("Holds forward" if sum_r(jn) > 0 and sum_r(jn) > sum_r(mine) else "not shown to hold forward")
    o = Out("H158", "H135 forward: which long rule did best")
    outs.append(o)
    B = joined(live, 5.0, 3.0)
    st, cut = due_at([nth_close(B, NEED)], src.now, D9DEC)
    if st == "wait":
        o.not_due("%d of 30 closed joined longs of B%s" % (len(B), note),
                  eta(len(B), NEED, REGISTERED, src.now) + ", 2027-12-09 at the latest")
        return outs
    if st == "few":
        o.say("B has %d closed joined longs of 30 by 9 Dec 2027: read at the cap" % len(B))
        cut = D9DEC
    live, old = before(live, cut), before(old, cut)
    holds = []
    o.say("read at %s UTC%s" % (utc(cut), note))
    for nm, x in (("A", joined(old, 5.0, 3.0)), ("B", joined(live, 5.0, 3.0)), ("C", old), ("D", live),
                  ("E", joined(old, 2.0, 2.0)), ("F", joined(live, 1.0, 4.0))):
        fall, total = fall_r([(s["t_out"], s["r"]) for s in x]), sum_r(x)
        ok = len(x) >= NEED and total > 0
        o.say("  %s: %d longs, %+.2fR, worst fall %.2fR: %s" % (
            nm, len(x), total, fall, "too few" if len(x) < NEED else "holds forward" if ok else "does not hold forward"))
        if ok:
            holds.append((total, fall, nm))                          # the most R; ties: the smaller (less negative) fall
    best = max(holds)[2] if holds else None
    o.num = {"best": best}
    o.result("no long rule shown to hold forward" if not holds else "H135's choice repeats forward" if best == "F"
             else "H135's choice does not repeat: best forward = %s" % best)
    return outs


# =====================================================================================
# H159
# =====================================================================================
def h159_rows(src):
    """Closed gold and silver setups since the registration with their opening Lead in their own direction, C's bar and R
    at three costs. -> (rows, setups with no journal line, why the read is impossible or None)"""
    rows, lost = [], 0
    for a in METALS:
        path = os.path.join(src.root, "research", "out", "h130_metals_members", "trades_trail_%s.csv" % a)
        if not os.path.exists(path):
            return [], 0, "H130's per-setup file is missing: %s" % path
        with io.open(path, encoding="utf-8", newline="") as fh:
            past = [(int(float(r["t_in_ms"])), _f(r["lead_dir"])) for r in csv.DictReader(fh)]
        past = [(t, v) for t, v in past if t < ms("2026-12-01") and v is not None]           # "to 30 Nov 2026" (9552)
        for t in src.trades("b_trail_setups", [a]):
            if t["t_in"] < ms("2026-12-01"):
                continue
            rec = src.deciding(a, t["t_in"])
            lead = None if rec is None or rec["edge"] is None else t["side"] * rec["edge"]
            if t["t_in"] >= REGISTERED:
                win = [v for x, v in past if t["t_in"] - 365 * DAY <= x < t["t_in"]]
                risk = abs(t["p_in"] - t["stop0"])
                r = dict((c, (t["side"] * (t["p_out"] - t["p_in"]) - k * (t["p_in"] + t["p_out"])) / risk)
                         for c, k in (("eng", ENGINE_COST[a]), ("c05", 0.0005), ("c10", 0.0010)))
                lost += lead is None
                rows.append(dict(t, lead=lead, bar=quantile(win, 0.90) if win else None, **r))
            if lead is not None:
                past.append((t["t_in"], lead))
    return rows, lost, None


def h159(src):
    outs = [Out("H159", "gold and silver, C (opening Lead in the metal's own top tenth of a year), both sides"),
            Out("H159", "gold and silver, C, longs only")]
    rows, lost, why = h159_rows(src)
    if why:
        return [o.cannot(why) for o in outs]
    note = "" if not lost else "; %d setups have no journal line at their opening" % lost
    for o, mine in zip(outs, (rows, [r for r in rows if r["side"] == 1])):
        jn = [r for r in mine if None not in (r["lead"], r["bar"]) and r["lead"] >= r["bar"]]
        st, cut = due_at([nth_close(jn, NEED)], src.now, D9DEC)
        if st == "wait":
            o.not_due("%d of 30 closed joined setups%s" % (len(jn), note),
                      eta(len(jn), NEED, REGISTERED, src.now) + ", 2027-12-09 at the latest")
            continue
        if st == "few":
            o.few("%d closed joined setups of 30 by 9 Dec 2027%s" % (len(jn), note))
            continue
        for nm, x in (("joined", before(jn, cut)), ("every setup (description)", before(mine, cut))):
            s = dict((c, sum(r[c] for r in x)) for c in ("eng", "c05", "c10"))
            o.say("%s: %d, %+.2fR at the engine's cost, %+.2fR at 0.05%%, %+.2fR at 0.10%%" % (nm, len(x), s["eng"], s["c05"], s["c10"]))
            if nm == "joined":
                o.num = dict(s, n=len(x))
        o.say("read at %s UTC%s" % (utc(cut), note))
        o.result("Holds forward" if o.num["c05"] > 0 and o.num["c10"] > 0 else "Does not hold forward")
    return outs


# =====================================================================================
# H160: the dates only (research/h160_placebo_forward.py runs the draws)
# =====================================================================================
H160_FROM = ms("2026-11-22 12:00")


def h160_gate(src):
    """{study: (the window's end or None, why it is not due or None)}"""
    trs = [t for t in src.trades("b_targets") if t["t_in"] >= H160_FROM]
    st, cut = due_at([nth_close(trs, 300)], src.now)
    out = {}
    for s in ("H81b", "H82b"):
        out[s] = (cut, None) if st == "due" else (None, ("%d of 300 closed b_targets trades" % len(trs), eta(len(trs), 300, H160_FROM, src.now)))
    for s, d in (("H84", "2027-05-22"), ("H86", "2027-05-22"), ("H80", "2027-11-22"), ("H83", "2027-11-22"), ("H85", "2027-11-22")):
        first = ms("2026-11-22" if s in ("H83", "H84") else "2026-11-11")
        out[s] = (ms(d), None) if src.now >= ms(d) else (
            None, ("day %d of %d of the window" % ((src.now - first) // DAY, (ms(d) - first) // DAY), "read on " + d))
    return out


def h160(src):
    outs = []
    for s, (cut, why) in h160_gate(src).items():
        o = Out("H160", "the placebo study %s on the forward window" % s)
        outs.append(o)
        if why:
            o.not_due(*why)
        else:
            o.status = "due"
            o.say("due, the window ends at %s UTC; the draws are run by research/h160_placebo_forward.py --study %s" % (utc(cut), s))
    return outs


# =====================================================================================
# H161
# =====================================================================================
BOOKS3 = (("b_targets", "current"), ("b_trend30", "trend30"), ("b_wait_stop", "wait"))
SLICES2 = (("eight markets", MARKETS), ("BTC+ETH", CRYPTO))


def results(src, study):
    """The books' part of one history study's results.json."""
    for p in (os.path.join(src.root, "research", "out", "queue", study, "results.json"),
              "/data/research_queue/out/%s/results.json" % study):
        d = src.json(p)
        if d:
            return d["books"]
    return None


def book_start(src, book):
    s = [x for x in (src.first_bar(book, a) for a in MARKETS) if x is not None]
    return min(s) if s else None


def cost_sides(src):
    """{market: the fee a side the Setups books are charged} from the engine's own settings."""
    src.imports()
    from engine15 import shadows
    from engine15.config import CFG
    return dict((a, shadows.asset_cfg(a, dict(CFG))["cost_side"]) for a in MARKETS)


def at_cost(t, fee, f, s=0.0):
    """H88's arithmetic (placebo.study_costs): the trade's R at a fee of f a side and an entry slip of s, from the fees it
    carried at `fee` a side."""
    fees_r = t["fees"] / t["risk"]
    return t["r"] + fees_r - f / fee * fees_r - s * t["p_in"] / abs(t["p_in"] - t["stop0"])


def h161(src, costs=cost_sides):
    return [h161_year(src), h161_fee(src, costs), h161_2027(src)]


def h161_year(src):
    o = Out("H161", "H87 forward: the first 12 months' sum of R beside history's band")
    read, first = ms("2027-11-22"), ms("2026-11-11")
    if src.now < read:
        return o.not_due("day %d of %d" % ((src.now - first) // DAY, (read - first) // DAY), "read on 2027-11-22")
    start, hist, words = dict((b, book_start(src, b)) for b, _k in BOOKS3), results(src, "H87"), []
    if None in start.values() or not hist:
        return o.cannot("no first live bar in the state, or H87's results.json is missing")
    for b, k in BOOKS3:
        y = datetime.fromtimestamp(start[b] / 1000.0, tz=timezone.utc)
        end = int(y.replace(year=y.year + 1).timestamp() * 1000)
        trs = [t for t in src.trades(b) if t["t_in"] < end and t["t_out"] < read and t["r"] is not None]
        for (sl, aa), key in zip(SLICES2, ("pooled_all", "vault_all")):
            x, q = [t for t in trs if t["asset"] in aa], hist[k][key]["block3"]["sum12_q"]
            w = "below" if sum_r(x) < q[0] else "above" if sum_r(x) > q[4] else "inside"
            words.append("%s, %s: %s history's range" % (b, sl, w))
            o.say("  %s, %s: %d trades, %+.2fR; history's 5%% to 95%% is %+.1fR to %+.1fR" % (b, sl, len(x), sum_r(x), q[0], q[4]))
    return o.result("; ".join(words))


def h161_fee(src, costs):
    o = Out("H161", "H88 forward: does each book cover a fee of 0.05% a side on BTC and ETH")
    trs = [t for t in src.trades("b_targets") if t["t_in"] >= H160_FROM]
    coins = [t for t in trs if t["asset"] in CRYPTO]
    st, cut = due_at([nth_close(trs, 300), nth_close(coins, 100)], src.now)
    if st != "due":
        slow = min(((len(trs), 300), (len(coins), 100)), key=lambda x: x[0] / float(x[1]))
        return o.not_due("%d of 300 closed b_targets trades, %d of 100 on BTC and ETH" % (len(trs), len(coins)),
                         eta(slow[0], slow[1], H160_FROM, src.now))
    hist = results(src, "H88")
    if not hist:
        return o.cannot("H88's results.json is missing")
    fee, words = costs(src), []
    o.say("read at %s UTC; forward = every trade closed since the book's first live bar" % utc(cut))
    for b, k in BOOKS3 + (("b_trail_setups", None),):
        x = [t for t in before(src.trades(b, CRYPTO), cut) if t["r"] is not None and t["risk"]]

        def mean_at(f, s=0.0):
            return sum(at_cost(t, fee[t["asset"]], f, s) for t in x) / max(1, len(x))
        _m, lo, hi = day_range([(at_cost(t, fee[t["asset"]], 0.0005), day_of(t["t_out"])) for t in x])
        w = "covers the member's fee forward" if lo is not None and lo > 0 else \
            "does not cover it" if hi is not None and hi < 0 else "undecided"
        per = (mean_at(0.0) - mean_at(0.0001)) / 0.01                # R a trade lost per 1 point of fee in %
        o.say("  %s: %d trades, mean %+.3fR at 0.05%%, 90%% range by day %s; break-even fee %s a side (history %s)%s" % (
            b, len(x), mean_at(0.0005), rng_text(lo, hi, "%+.3f"), "-" if not per else "%.3f%%" % (mean_at(0.0) / per),
            "-" if k is None else "%.3f%%" % hist[k]["vault"]["breakeven_fee_pct_at_slip0"],
            "; beside, no line" if k is None else ": " + w))
        for s in (0.0, 0.0002, 0.0005, 0.0010):
            o.say("      slip %.2f%%: " % (s * 100) + ", ".join("fee %.2f%% %+.3fR" % (f * 100, mean_at(f, s))
                                                               for f in (0.0002, 0.0005, 0.0010, 0.0015)))
        if k is not None:
            words.append("%s: %s" % (b, w))
    return o.result("; ".join(words))


def month_ci(trs, seed, draws=10000):
    """placebo.cluster_ci: calendar months of entry resampled, the 2.5% and 97.5% of the mean R per trade."""
    if not trs:
        return None, None
    import numpy as np
    um, inv = np.unique([utc(t["t_in"], 7) for t in trs], return_inverse=True)
    s = np.bincount(inv, weights=[t["r"] for t in trs], minlength=len(um))
    c = np.bincount(inv, minlength=len(um)).astype(float)
    idx = np.random.default_rng(seed).integers(0, len(um), size=(draws, len(um)))
    m = s[idx].sum(axis=1) / c[idx].sum(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def h161_2027(src):
    o = Out("H161", "H89 forward: calendar 2027 as one more year")
    read, first = ms("2028-01-03"), ms("2027-01-01")
    if src.now < read:
        return o.not_due("day %d of 365 of 2027" % max(0, (src.now - first) // DAY), "read on 2028-01-03")
    hist, words = results(src, "H89"), []
    if not hist:
        return o.cannot("H89's results.json is missing")
    for bi, (b, k) in enumerate(BOOKS3):
        trs = [t for t in src.trades(b) if first <= t["t_in"] < ms("2028-01-01") and t["t_out"] < read and t["r"] is not None]
        for si, ((sl, aa), key) in enumerate(zip(SLICES2, ("pooled", "vault"))):
            x, h = [t for t in trs if t["asset"] in aa], hist[k][key]["all"]
            lo, hi = month_ci(x, [2026112289, bi, si, 2027, 1])      # H89's seed and draw key for "this year alone"
            m0, m1 = h["sum_r"] / h["trades"], (h["sum_r"] + sum_r(x)) / (h["trades"] + len(x))
            w = "a positive year" if lo is not None and lo > 0 else "a negative year" if hi is not None and hi < 0 \
                else "a year that cannot be told from zero"
            o.say("  %s, %s: %d trades, mean %+.3fR, 95%% by month %s; adding it %s the sign of history (%+.4fR to %+.4fR)" % (
                b, sl, len(x), sum_r(x) / max(1, len(x)), rng_text(lo, hi, "%+.3f"), "turns" if m0 * m1 < 0 else "does not turn", m0, m1))
            words.append("%s, %s: 2027 is %s" % (b, sl, w))
    return o.result("; ".join(words))


# =====================================================================================
# H162
# =====================================================================================
H54_GROUPS = (("crypto", CRYPTO), ("metals", METALS), ("fx", ("USDJPY",)), ("energy", ("WTI", "BRENT")))
H54_PAIRS = (("meanrev", "stochrsi", ("crypto", "metals", "fx", "energy")),   # where H54 measured the pair; its M1 was
             ("momentum", "flow", ("crypto",)))                              # positive in every one of these groups
NOT_CARDS = ("all", "base", "owner")                                 # card_overlap.NOT_CARDS
_VOICES = re.compile(r'"voices": (\[.*?\])')


def journal_pulls(src, t0, t1):
    """{asset: (close times, {voice: [up - down, or None]}, the voters)}, closes in [t0, t1]."""
    out = {}
    for _d, path in day_files(src.journal_dir, day_of(t0), day_of(t1)):
        with open_day(path) as fh:
            for line in fh:
                a, t, v = _ASSET.search(line[:300]), _TIME.search(line[:300]), _VOICES.search(line)
                if not a or not t or not v or not t0 <= ms(t.group(1)) <= t1:
                    continue
                ts, pull, voters = out.setdefault(a.group(1), ([], {}, set()))
                for x in json.loads(v.group(1)):
                    col = pull.setdefault(x["voice"], [])
                    col.extend([None] * (len(ts) - len(col)))
                    col.append(x["up"] - x["down"])
                    if x.get("trust"):
                        voters.add(x["voice"])
                ts.append(ms(t.group(1)))
    for ts, pull, _v in out.values():
        for col in pull.values():
            col.extend([None] * (len(ts) - len(col)))
    return out


def speaks_of(src, asset, voices, closes):
    """{voice: [does it speak at this close]} by card_overlap's definition (at least one of its readings is not zero), from
    the evidence store: the journal does not carry it. None when the store is not here or lacks a session."""
    src.imports()
    import numpy as np
    from engine15 import evcache, model
    st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, GROUP_OF[asset], asset))
    if not st.load():
        return None
    tms, want = np.asarray(st.times_ms(), dtype="int64"), np.asarray(closes, dtype="int64") - BAR
    at = np.searchsorted(tms, want)
    if at.max() >= len(tms) or not np.array_equal(tms[at], want):
        return None
    X = np.asarray(st.X()[at.min():at.max() + 1])[at - at.min()]
    return dict((v, (np.abs(X[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS.get(v) else np.zeros(len(at), bool))
                for v in voices)


def h162(src, speaks=speaks_of, min_both=2000):
    outs = [Out("H162", "1. do the two near-duplicate pairs repeat"), Out("H162", "2. still no duplicates among the voters")]
    t0, t1 = ms("2026-11-17 06:15"), ms("2027-05-17")                # the last session, 16 May 23:45, closes at 00:00
    if src.now < t1:
        return [o.not_due("day %d of 181 of the window" % ((src.now - t0) // DAY), "read on 2027-05-17") for o in outs]
    src.imports()
    import numpy as np
    import card_overlap as co
    J, talk = journal_pulls(src, t0 + BAR, t1), {}
    for _g, aa in H54_GROUPS:
        for a in aa:
            if a not in J:
                return [o.cannot("no journal lines of %s in the window" % a) for o in outs]
            talk[a] = speaks(src, a, sorted(J[a][1]), J[a][0])
            if talk[a] is None:
                return [o.cannot("the journal does not say whether a voice speaks at a session; the evidence store that does "
                                 "(data/evcache/%s/%s) is not here or lacks sessions: run this on the box" % (GROUP_OF[a], a))
                        for o in outs]

    def m1(assets, x, y):
        """The mean over the group's markets of the rank correlation of the two pulls where both speak, or None."""
        vals = []
        for a in assets:
            pull = J[a][1]
            if x in pull and y in pull:
                p, q = np.array(pull[x], float), np.array(pull[y], float)
                both = np.asarray(talk[a][x]) & np.asarray(talk[a][y]) & np.isfinite(p) & np.isfinite(q)
                if int(both.sum()) >= min_both:
                    v = co.spearman(p[both], q[both])
                    vals += [v] if v == v else []
        return sum(vals) / len(vals) if vals else None
    o, repeats = outs[0], []
    for x, y, gg in H54_PAIRS:
        got = [(g, m1(dict(H54_GROUPS)[g], x, y)) for g in gg]
        o.say("  %s with %s: %s" % (x, y, ", ".join("%s %s" % (g, "not measurable" if v is None else "%+.3f" % v) for g, v in got)))
        have = [v for _g, v in got if v is not None]
        if have:
            repeats.append(("%s with %s" % (x, y), all(v >= 0.70 for v in have)))
    if not repeats:
        o.cannot("neither pair speaks together on 2,000 sessions of any market")
    elif all(ok for _n, ok in repeats):
        o.result("The near-duplicates repeat forward")
    else:
        o.result("do not repeat: " + ", ".join(nm for nm, ok in repeats if not ok))
    o, dup, n = outs[1], [], 0
    voters = dict((g, set.union(*[J[a][2] for a in aa]) - set(NOT_CARDS)) for g, aa in H54_GROUPS)
    names = sorted(set.union(*voters.values()))
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            v = [m1(aa, x, y) for g, aa in H54_GROUPS if x in voters[g] and y in voters[g]]
            S, k = co.across_groups([None if z is None else abs(z) for z in v])
            n += k > 0
            if S >= 0.85:
                dup.append("%s with %s (%.2f)" % (x, y, S))
    o.say("%d pairs of voters measured, each in the groups where both vote; H54's other voices are not read here" % n)
    o.result("Still no duplicates" if not dup else "duplicates: " + ", ".join(dup))
    return outs


# =====================================================================================
# H163
# =====================================================================================
# H65's first-half cut points of the stop distance (% of the entry), thirds per market, as (the trade below, the cut, the
# trade above). H65 wrote them nowhere; they are recomputed from H88's saved trades of the same replay (the box,
# /data/research_queue/out/H88/trades_*.json, entries before 2023-06-08). Six markets give H65's first-half count and mean
# R to the last digit. BTC gives the same count and a mean 0.00005R off, ETH 522 trades where H65 had 523: there one trade
# can have moved a cut, no further than its neighbours, so a forward trade between them is reported as "on a cut".
H65_CUTS = {"BTCUSDT": ((2.80467, 2.80528, 2.82614), (3.99481, 3.99864, 4.00708)),
            "ETHUSDT": ((3.32451, 3.34760, 3.35526), (4.63872, 4.64763, 4.65637)),
            "XAUUSD": ((0.78472,) * 3, (1.01017,) * 3), "XAGUSD": ((1.62808,) * 3, (2.09275,) * 3),
            "USDJPY": ((0.32966,) * 3, (0.48600,) * 3), "SPX": ((1.34847,) * 3, (1.97479,) * 3),
            "WTI": ((2.08934,) * 3, (2.94747,) * 3), "BRENT": ((1.93329,) * 3, (2.67457,) * 3)}
CELLS = (("long", 1), ("short", -1), ("with the 30-day move", 1), ("against the 30-day move", -1),
         ("higher-timeframe bias with", 1), ("tide with", 1), ("stop tightest third", -1), ("stop middle third", 1),
         ("stop widest third", 1), ("after a stop, the other side", -1))


def h163_cells(src, trs, every, move30):
    """-> ({cell: [R]}, trades on a cut, trades with no journal line). every: the book's whole record, for "the trade
    before". move30(asset, deciding close in ms) -> the move of the last 30 days, or None."""
    out, on_cut, lost, prev = dict((c, []) for c, _s in CELLS), 0, 0, {}
    for a in MARKETS:
        p = None
        for t in sorted((t for t in every if t["asset"] == a), key=lambda t: t["t_in"]):
            prev[(a, t["t_in"])] = p
            p = t
    for t in trs:
        a, s, r = t["asset"], t["side"], t["r"]
        out["long" if s > 0 else "short"].append(r)
        rec = src.deciding(a, t["t_in"])
        if rec is None:
            lost += 1
        else:
            if rec["bias"] == s:
                out["higher-timeframe bias with"].append(r)
            if rec["tide"] and (rec["tide"] > 0) == (s > 0):
                out["tide with"].append(r)
        mv = move30(a, t["t_in"])
        if mv:
            out["with the 30-day move" if (mv > 0) == (s > 0) else "against the 30-day move"].append(r)
        d = abs(t["p_in"] - t["stop0"]) / t["p_in"] * 100.0
        lo, hi = H65_CUTS[a]
        on_cut += lo[0] < d < lo[2] or hi[0] < d < hi[2]
        out["stop tightest third" if d <= lo[1] else "stop middle third" if d <= hi[1] else "stop widest third"].append(r)
        b = prev.get((a, t["t_in"]))
        if b is not None and b["why_out"].split("+")[-1] == "STOP" and b["side"] != s:
            out["after a stop, the other side"].append(r)
    return out, on_cut, lost


def cells_word(cells):
    """Part B's line -> (word, readable cells, cells with history's sign)"""
    read = [(c, s) for c, s in CELLS if len(cells[c]) >= NEED]
    n, k = len(read), sum(1 for c, s in read if s * sum(cells[c]) > 0)
    if n < 6:
        return "too few", n, k
    need = {10: 8, 9: 7, 8: 7, 7: 6, 6: 6}[n]
    return ("the post-mortem repeats forward" if k >= need else "does not repeat" if 2 * k <= n else "mixed"), n, k


def mover(src):
    """h65.rows_of's 30-day move at the deciding bar of an entry, on the stored bars."""
    cache = {}

    def f(asset, t_in):
        if asset not in cache:
            df = src.bars(asset)
            from engine15 import data
            cache[asset] = ([int(x) for x in data.to_ms(df.index)], df["close"].values)
        t, c = cache[asset]
        k = bisect_right(t, t_in - 1) - 1 - FILL_DELAY.get(asset, 0)         # the last bar before the entry bar, less the delay
        i = bisect_right(t, t[k] - 30 * DAY - 1)                             # the first bar at or after 30 days earlier
        return None if k < 0 or i <= 0 else float(c[k] / c[i] - 1.0)
    return f


def episodes(t, close, held, eq, lo, n, turns, win=96, pct=0.05):
    """H66's episodes on one coin: a short held at a close and a close 96 bars later at least 5% higher; the next one is
    looked for after those bars. turns: the entry bars of its longs. -> [(end bar's open, lost?, turned long inside?)]"""
    out, k = [], lo
    while k + win < n:
        if held[k] == -1 and close[k + win] / close[k] - 1.0 >= pct:
            z = k + win
            out.append((t[z], bool(eq[z] < eq[k]), any(k < i <= z for i in turns)))
            k = z
        else:
            k += 1
    return out


def book_bars(src, book, asset, since):
    """The book's trades opened from `since` on one coin, as h63 setups on the stored bars, the open one included.
    -> (index, open times, {"open", "high", "low", "close"}, setups)"""
    import numpy as np
    import h63_member_wallet as h63
    from engine15 import data
    df = src.bars(asset)
    keep = np.asarray(data.to_ms(df.index), dtype="int64") >= since - 5 * DAY
    df = df[keep]
    tms = np.asarray(data.to_ms(df.index), dtype="int64")
    px = dict((k, df[k].values.astype(float)) for k in ("open", "high", "low", "close"))

    def ix(t):
        i = int(np.searchsorted(tms, int(t)))
        if i >= len(tms) or tms[i] != int(t):
            raise RuntimeError("no stored %s bar at %s" % (asset, utc(int(t))))
        return i
    out = [h63.setup_of(asset, t["side"], t["p_in"], t["stop0"], ix(t["t_in"]), ix(t["t_out"]), t["p_out"], t["why_out"],
                        t["target_1"], px) for t in src.trades(book, [asset]) if t["t_in"] >= since]
    s = src.book(book, asset)
    if s.get("pos") and since <= int(s["t_in_ms"]) <= tms[-1]:
        out.append(h63.setup_of(asset, s["pos"], s["entry"], s["stop0"], ix(s["t_in_ms"]), None, None, None, s.get("t1"), px,
                                t1_hit=s.get("t1_hit"), last=len(tms) - 1))
    return df.index, tms, px, out


def book_episodes(src, book, since):
    """H66's episodes of one book on BTC and ETH, its equity marked at 1x (h63.walk: one wallet a coin, no funding)."""
    src.imports()
    import h63_member_wallet as h63
    fee, eps = cost_sides(src), []
    for a in CRYPTO:
        idx, tms, px, setups = book_bars(src, book, a, since)
        n, lo = len(tms), int((tms < since).sum())
        held, eq = [0] * n, [None] * n
        if setups:
            w = h63.walk(h63.context(setups, {a: px}, idx, fee[a]), lo, n, lambda W, _d, s, _o: (W / s["entry"], ""),
                         funding_on=False, worst_px=False)
            eq = [None] * lo + [float(x) for x in w["eq"]]
        for s in setups:
            for k in range(s["i_in"], n if s["i_out"] is None else s["i_out"]):
                held[k] = s["side"]
        eps += episodes([int(x) for x in tms], px["close"], held, eq, lo, n, [s["i_in"] for s in setups if s["side"] == 1])
    return sorted(eps)


def h163(src, move30=None, find=book_episodes):
    return [h163_delay(src), h163_b(src, move30), h163_c(src, find)]


def h163_since(src, book):
    return [t for t in src.trades(book) if t["t_in"] >= H160_FROM and t["r"] is not None]


def h163_delay(src):
    o = Out("H163", "Part A (H64): what entering one bar later costs on BTC and ETH")
    coins = [t for t in h163_since(src, "b_targets") if t["asset"] in CRYPTO]
    st, cut = due_at([nth_close(coins, 100)], src.now)
    if st != "due":
        return o.not_due("%d of 100 closed BTC and ETH trades" % len(coins), eta(len(coins), 100, H160_FROM, src.now))
    for book in ("b_targets", "b_trail_setups"):
        pc, rr, short = [], [], 0
        for a in CRYPTO:
            df = src.bars(a)
            from engine15 import data
            nxt = dict(zip((int(x) for x in data.to_ms(df.index)), df["open"].values))
            for t in before([t for t in h163_since(src, book) if t["asset"] == a], cut):
                if t["t_in"] + BAR not in nxt:
                    short += 1
                    continue
                pc.append(t["side"] * (float(nxt[t["t_in"] + BAR]) - t["p_in"]) / t["p_in"] * 100.0)
                rr.append(pc[-1] / (abs(t["p_in"] - t["stop0"]) / t["p_in"] * 100.0))
        m, lo, hi = mean_range(pc)
        text = "%s: %d trades, mean cost %s of price, 90%% range %s, %s%s" % (
            book, len(pc), "-" if m is None else "%+.4f%%" % m, rng_text(lo, hi, "%+.4f", "%"),
            "-" if not rr else "%+.3fR" % (sum(rr) / len(rr)), "" if not short else "; %d have no next bar stored" % short)
        if book == "b_targets":
            if m is None:
                return o.cannot("the stored bars hold none of the bars after the entries")
            o.say("read at %s UTC; %s" % (utc(cut), text))
            o.num = {"mean": m, "lo": lo, "hi": hi}
        else:
            o.say("beside, no line: " + text)
    m, lo, hi = o.num["mean"], o.num["lo"], o.num["hi"]
    return o.result("agrees with history" if lo <= 0 <= hi and abs(m) <= 0.10 else
                    "differs: the delay %s %.3f%%" % ("cost" if m > 0 else "saved", abs(m)))


def h163_b(src, move30=None):
    o = Out("H163", "Part B (H65): do the post-mortem's ten cells keep their sign")
    mine = h163_since(src, "b_targets")
    st, cut = due_at([nth_close(mine, 300)], src.now)
    if st != "due":
        return o.not_due("%d of 300 closed trades" % len(mine), eta(len(mine), 300, H160_FROM, src.now))
    word = None
    for book, head in (("b_targets", "read at %s UTC, b_targets" % utc(cut)), ("b_trail_setups", "beside, no line, b_trail_setups")):
        c, on_cut, lost = h163_cells(src, before(h163_since(src, book), cut), src.trades(book), move30 or mover(src))
        w, n, k = cells_word(c)
        o.say("%s: %d of %d readable cells have history's sign%s" % (
            head, k, n, "" if not lost else "; %d trades have no journal line" % lost))
        for nm, s in CELLS:
            o.say("  %-30s history %s  %3d trades, mean %s" % (
                nm, "+" if s > 0 else "-", len(c[nm]), "-" if not c[nm] else "%+.3fR" % (sum(c[nm]) / len(c[nm]))))
        if word is None:
            word, o.num = w, {"readable": n, "same_sign": k, "on_cut": on_cut}
            if on_cut:
                o.say("  %d trades sit on a cut that is known only to within one trade (see H65_CUTS)" % on_cut)
    o.say("The cells are not independent; in a falling market \"short\" is positive and \"against the 30-day move\" nearly empty.")
    return o.result(word)


def h163_c(src, find=book_episodes):
    o = Out("H163", "Part C (H66): sudden rallies while the book is short")
    last = ms("2027-11-22")
    try:
        eps = find(src, "b_targets", H160_FROM)
    except (ImportError, RuntimeError, IOError) as e:
        return o.cannot("the episodes need the stored BTC and ETH bars (%s): run this on the box" % e)
    cut = midnight_after(eps[29][0]) if len(eps) >= 30 else None
    if (cut is None or src.now < cut) and src.now < last:
        return o.not_due("%d of 30 episodes" % len(eps), eta(len(eps), 30, H160_FROM, src.now) + ", 2027-11-22 at the latest")
    cut = min(cut or last, last)
    eps = [e for e in eps if e[0] < cut]
    if len(eps) < 30:
        return o.few("%d episodes of 30 by 22 Nov 2027" % len(eps), "too few")
    n, lost, turned = float(len(eps)), sum(e[1] for e in eps), sum(e[2] for e in eps)
    o.num = {"n": len(eps), "lost": lost, "turned": turned}
    o.say("read at %s UTC: %d episodes; the book lost in %d (%.0f%%; history 93%%), turned long within 24 hours in %d (%.0f%%; "
          "history 26%%)" % (utc(cut), n, lost, 100 * lost / n, turned, 100 * turned / n))
    try:
        b = [e for e in find(src, "b_trail_setups", H160_FROM) if e[0] < cut]
        o.say("beside, no line, b_trail_setups: %d episodes, lost in %d, turned long in %d" % (len(b), sum(e[1] for e in b), sum(e[2] for e in b)))
    except RuntimeError as e:
        o.say("beside: b_trail_setups could not be marked (%s)" % e)
    return o.result("repeats forward" if lost >= 0.75 * n and turned < 0.5 * n else "does not repeat")


# =====================================================================================
# H164
# =====================================================================================
def wallet_bands(h73, draws=10000, seed=20261209164):
    """The 5% and 95% quantiles of six-month compounded paths drawn from H73's history months, per book's primary cell."""
    import numpy as np
    out = {}
    for b, _k in BOOKS3:
        R = np.array(list(h73["cells"]["%s|S2|f05" % b]["monthly_returns"].values()), float)
        idx = np.random.default_rng(seed).integers(0, len(R), size=(draws, 6))
        v = (np.prod(1.0 + R[idx], axis=1) - 1.0) * 100.0
        out[b] = {"months": len(R), "q05_pct": float(np.percentile(v, 5)), "q95_pct": float(np.percentile(v, 95))}
    return {"hypothesis": "H164 Part A: written before any forward wallet was walked", "draws": draws, "seed": seed,
            "cell": "S2 (100% per coin), fee 0.05% a side", "source": "research/out/h73_wallet_real_fees/results.json",
            "books": out}


def walk_wallet(src, book, t0, t1, fee):
    """H73's S2 wallet (h63.walk and h63.member_sizer, unchanged) on one book's BTC and ETH trades entered from t0, marked
    at the last close before t1, funding from the stored series. -> (gain %, trades joined)"""
    import numpy as np
    import h63_member_wallet as h63
    A = dict((a, book_bars(src, book, a, t0)) for a in CRYPTO)
    idx, tms = A["BTCUSDT"][0], A["BTCUSDT"][1]
    if not np.array_equal(tms, A["ETHUSDT"][1]) or tms[-1] < t1 - BAR:
        raise RuntimeError("the stored bars of BTC and ETH do not both hold every session of the window")
    setups = sorted((s for a in CRYPTO for s in A[a][3]), key=lambda s: (s["i_in"], h63.ORDER[s["coin"]]))
    fund = dict((a, h63.funding_bars(a, idx)[:2]) for a in CRYPTO)
    late = [a for a in CRYPTO if not len(fund[a][0]) or tms[fund[a][0][-1]] < t1 - DAY]
    if late:
        raise RuntimeError("the stored funding series of %s ends before the window does" % " and ".join(late))
    lo, hi = int(np.searchsorted(tms, t0)), int(np.searchsorted(tms, t1))
    ctx = h63.context(setups, dict((a, A[a][2]) for a in CRYPTO), idx, fee, fund)
    w = h63.walk(ctx, lo, hi, h63.member_sizer(h63.SIZINGS["S2"]))
    return (float(w["eq"][-1]) / h63.START_W - 1.0) * 100.0, w["joined"]


def h164(src, walk=walk_wallet):
    return [h164_a(src, walk)] + h164_b(src)


def h164_a(src, walk):
    o = Out("H164", "Part A (H73): one member wallet a book over six months, beside history's band")
    t0, t1 = ms("2026-12-01"), ms("2027-06-01")
    if src.now < t1:
        return o.not_due("day %d of 182 of the window" % ((src.now - t0) // DAY), "read on 2027-06-01")
    bands = src.json(src.bands_path)
    if not bands:
        return o.cannot("the history quantiles must be on file before a forward wallet is walked, and %s is missing "
                        "(--write-h164-bands writes it from history)" % src.bands_path)
    src.imports()
    words = []
    try:
        for b in ("b_targets", "b_trend30", "b_wait_stop", "b_trail_setups"):
            g5, g10, g2 = [walk(src, b, t0, t1, f) for f in (0.0005, 0.0010, 0.0002)]
            q = bands["books"].get(b)
            text = "  %s: %+.1f%% at 0.05%% a side (%+.1f%% at 0.10%%, %+.1f%% at 0.02%%), %d trades joined" % (b, g5[0], g10[0], g2[0], g5[1])
            if q is None:
                o.say(text + "; beside, no line")
                continue
            words.append("%s: %s" % (b, "below it" if g5[0] < q["q05_pct"] else "above it" if g5[0] > q["q95_pct"] else "inside history's range"))
            o.say(text + "; history's 5%% to 95%% is %+.1f%% to %+.1f%%" % (q["q05_pct"], q["q95_pct"]))
    except RuntimeError as e:
        return o.cannot(str(e))
    return o.result("; ".join(words))


def h164_b(src):
    o1 = Out("H164", "Part B line 1 (H148): the members' copy more than 25.0R below its best, on any day")
    o2 = Out("H164", "Part B line 2 (H148): the copy's year beside the crash test's bands")
    m = (src.json(src.members_path) or {}).get("members") or {}
    if not m.get("since"):
        return [o.cannot("no members' copy in %s" % src.members_path) for o in (o1, o2)]
    dd, start, end = m.get("dd") or {}, ms(m["since"][:10]), ms("2027-12-08")
    jn = sorted((ms(x["closed_utc"][:16].replace("T", " ")), float(x["r"])) for x in m.get("settled") or [] if x.get("joined"))
    n, cum, peak = int(dd.get("n") or 0), float(dd.get("cum") or 0.0), float(dd.get("peak") or 0.0)
    whole = len(jn) == n                                             # no joined trade has dropped off the 300 kept yet
    worst = -fall_r(jn) if whole else dd.get("worst")                # "worst": read if the engine ever keeps it
    gap = ("engine15/members_view.py drawdown_update keeps the running sum and the peak, not the worst fall, and \"settled\" "
           "keeps the last 300 BTC and ETH setups: %d of the %d joined trades are gone" % (n - len(jn), n))
    if max(worst or 0.0, peak - cum) > 25.0:
        o1.result("the crash test understated the fall (%.1fR)" % max(worst or 0.0, peak - cum))
    elif worst is None:
        o1.cannot("whether the copy was ever more than 25.0R below its best cannot be told: " + gap)
    else:
        o1.not_due("it has not happened, %d joined trades so far" % n, "said on the day it does; checked at every run")
    if src.now < end and worst is not None:
        return [o1, o2.not_due("day %d of %d, %d joined trades" % ((src.now - start) // DAY, (end - start) // DAY, n), "read on 2027-12-08")]
    if whole and src.now >= end:
        jn = [x for x in jn if x[0] < end]
        n, cum, worst = len(jn), sum(r for _t, r in jn), -fall_r(jn)
    if src.now >= end and n < NEED:
        return [o1, o2.few("%d joined trades of 30" % n, "too few trades for a year like history's")]
    if worst is None:
        return [o1, o2.cannot(gap)]
    side = [x for x in ("the worst fall is below the band" if worst < 4.3 else "the worst fall is above the band" if worst > 18.6 else None,
                        "the sum is below the band" if cum < -8.2 else "the sum is above the band" if cum > 35.4 else None) if x]
    o2.num = {"n": n, "sum": cum, "worst": worst}
    o2.say("%d joined trades, sum %+.1fR (band -8.2R to +35.4R), worst fall %.1fR (band 4.3R to 18.6R)" % (n, cum, worst))
    return [o1, o2.result("; ".join(side) if side else "not contradicted")]


# =====================================================================================
# H165
# =====================================================================================
def h165(src):
    return [h165_book(src, "b_trend30", "b_targets"), h165_book(src, "b_trail_ema10", "b_trail_setups"), h165_s1(src)]


def h165_book(src, book, base):
    o = Out("H165", "%s at 60 closed trades against %s over the same days" % (book, base))
    trs, start = src.trades(book), book_start(src, book)
    if start is None:
        return o.cannot("no first live bar of %s in the state (late_starts)" % book)
    at = nth_close(trs, 60)
    if at is None:
        return o.not_due("%d of 60 closed trades" % len(trs), eta(len(trs), 60, start, src.now))
    # the scoreboard is written at every step, so its first row with 60 or more holds every close up to that same bar
    mine = [t for t in trs if t["t_out"] <= at]
    loose = [t for t in src.trades(base) if start <= t["t_out"] <= at]
    same = [t for t in loose if t["t_in"] >= start]                  # opened AND closed: the registered reading
    _m, lo, hi = mean_range([t["pnl"] for t in mine])
    word, net, net0 = verdict_word(len(mine), lo, hi), sum(t["pnl"] for t in mine), sum(t["pnl"] for t in same)
    o.num = {"word": word, "net": net, "base": net0, "n": len(mine)}
    o.say("frozen at the close of %s UTC: %d trades, net %+.2f$, 90%% range per trade %s, the scoreboard's word \"%s\"" % (
        utc(at), len(mine), net, rng_text(lo, hi, unit="$"), word))
    o.say("%s opened and closed over the same days: %d trades, net %+.2f$ (closed over the same days, the looser reading: %d, "
          "%+.2f$)" % (base, len(same), net0, len(loose), sum(t["pnl"] for t in loose)))
    ids = set((t["asset"], t["t_in"], t["side"]) for t in same)
    c = [sum(t["pnl"] for t in x if t["asset"] in CRYPTO) for x in (mine, same)]
    o.say("beside: BTC and ETH alone %+.2f$ against %+.2f$; %d trades are in both books" % (
        c[0], c[1], sum((t["asset"], t["t_in"], t["side"]) in ids for t in mine)))
    for nm, s in (("longs", 1), ("shorts", -1)):
        o.say("beside: %s %s" % (nm, " against ".join("%d, %+.2f$" % (len(x), sum(t["pnl"] for t in x))
                                                     for x in ([t for t in mine if t["side"] == s], [t for t in same if t["side"] == s]))))
    o.say("beside: marked equity at the state's own time, not the read's: %.0f$ against %.0f$" % tuple(
        sum(float(src.book(b, a).get("equity_marked") or 0.0) for a in MARKETS) for b in (book, base)))
    return o.result("Ahead of its base" if word == "ahead" and net > net0 else
                    "Behind its base" if net < net0 and word != "ahead" else "no difference shown")


def read_signals(path):
    """signals.read_log: every event once, in order (a trail signal's stop_moved lines are left out: not needed here)."""
    out, seen = [], set()
    with io.open(path, encoding="utf-8") as fh:
        for ln in fh:
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get("ev") != "stop_moved" and (e.get("k"), e.get("ev")) not in seen:
                seen.add((e.get("k"), e.get("ev")))
                out.append(e)
    return out


def h165_s1(src):
    """signals.scoreboard's "follow" record of the b_targets signals at the moment it first shows 30 closed."""
    o = Out("H165", "S1 (H53): the followable record of the b_targets signals at 30 closed")
    if not os.path.exists(src.signals_path):
        return o.cannot("no signals log at %s" % src.signals_path)
    ev = [e for e in read_signals(src.signals_path) if e.get("t") and ms(e["t"][:16].replace("T", " ")) < src.now]
    sent = dict((e["k"], e) for e in ev if e["ev"] == "signal" and e.get("rule") != "trail")
    filled = set(e["k"] for e in ev if e["ev"] == "filled")
    closed = [e for e in ev if e["ev"] == "closed" and e["k"] in sent and e["k"] in filled and e.get("pct") is not None]
    if len(closed) < NEED:
        first = min([e["t"][:16].replace("T", " ") for e in sent.values()] or [utc(src.now)])
        return o.not_due("%d of 30 closed followable trades" % len(closed), eta(len(closed), NEED, ms(first), src.now))
    x = [100.0 * float(e["pct"]) for e in closed[:NEED]]             # $ on $10,000 a signal (signals._sum)
    m, lo, hi = mean_range(x)
    o.num = {"mean": m, "lo": lo, "hi": hi}
    o.say("the 30th closed at %s UTC: net %+.2f$ on $10,000 a signal, mean %+.2f$, 90%% range per trade %s" % (
        closed[NEED - 1]["t"][:16].replace("T", " "), sum(x), m, rng_text(lo, hi, unit="$")))
    o.say("%d signals sent and %d filled by then; an interim reading: the commercial gate (100 signals, 60 days, \"ahead\") is "
          "unchanged" % tuple(sum(1 for e in ev if e["ev"] == w and e["k"] in sent and e["t"] <= closed[NEED - 1]["t"])
                              for w in ("signal", "filled")))
    return o.result(verdict_word(len(x), lo, hi))


# =====================================================================================
# H167, H168
# =====================================================================================
D10JUN = ms("2027-06-10")


def h167(src):
    outs = []
    for p in FX_PAIRS:
        o = Out("H167", "%s: the main rule's forward paper book" % p)
        outs.append(o)
        trs = src.csv_trades(os.path.join(src.live_dir, "fx_trades_%s.csv" % p), p)
        at = nth_close(trs, NEED)
        cut = D10JUN if at is None else min(midnight_after(at), D10JUN)
        if src.now < cut:
            o.not_due("%d of 30 closed trades" % len(trs), eta(len(trs), NEED, ms("2026-12-10 16:30"), src.now) + ", 2027-06-10 at the latest")
            continue
        trs = before(trs, cut)
        m, lo, hi = mean_range([t["pnl"] for t in trs])
        _d, dlo, dhi = day_range([(t["pnl"], day_of(t["t_out"])) for t in trs])
        o.num = {"n": len(trs), "lo": lo, "hi": hi}
        if trs:
            o.say("read at %s UTC: %d trades, net %+.2f$, mean %+.2f$, 90%% range %s; by day %s" % (
                utc(cut), len(trs), sum(t["pnl"] for t in trs), m, rng_text(lo, hi, unit="$"), rng_text(dlo, dhi, unit="$")))
        o.say("NOT passed, paper only; H166's history says this book loses, and one \"ahead\" among six would be unremarkable")
        o.result(verdict_word(len(trs), lo, hi) if trs else "no trades yet")
    return outs


def h168(src):
    o = Out("H168", "the FX regime card: its trend label against two naive guesses")
    rec = (src.json(src.fx_state_path) or {}).get("regime")
    if rec is None:
        return [o.cannot("no record of calls (key \"regime\") in %s" % src.fx_state_path)]
    calls = [dict(c, pair=p) for p, cc in rec.items() for c in cc]
    done = sorted((c for c in calls if c.get("ok") is not None and c["graded_day"] < day_of(src.now)), key=lambda c: c["graded_day"])
    end = None                                                       # the last day whose grades count
    if len(done) >= 360 and ms(done[359]["graded_day"]) + DAY <= D10JUN:
        end = done[359]["graded_day"]
    elif src.now >= D10JUN:
        end = day_of(D10JUN - DAY)
    if end is None:
        # the first call is of 10 Dec 2026 and is graded 20 daily bars later (six a week, the short Sunday bar included)
        t = max(src.now, ms("2027-01-03")) + int((360 - len(done)) / 36.0 * 7 * DAY)
        return [o.not_due("%d of 360 graded calls, %d waiting for their 20 daily bars" % (len(done), len(calls) - len(done)),
                          "about %s at six calls a daily bar, 2027-06-10 at the latest" % day_of(min(t, D10JUN)))]
    done = [c for c in done if c["graded_day"] <= end]
    if any(c.get("persist") is None or c.get("real") is None for c in done):
        return [o.cannot("a graded call carries no persistence baseline")]
    if not done:
        return [o.few("no graded call by 10 Jun 2027")]
    src.imports()
    return [h168_verdict(o, done, end)]


def h168_verdict(o, done, end):
    """H168's three legs and the score's own yes or no, with the history run's own functions."""
    import pandas as pd
    import h168_fx_regime as hist
    d = pd.DataFrame([{"pair": c["pair"], "day": c["day"], "trend": c["trend"], "score": int(c["score"]), "real": c["real"],
                       "persist": c["persist"], "ok": bool(c["ok"]), "ok_p": c["persist"] == c["real"]} for c in done])
    a, bs, days = hist.point(d), hist.bootstrap(d), sorted(d["day"].unique())
    mid = str((pd.Timestamp(days[0]) + (pd.Timestamp(days[-1]) - pd.Timestamp(days[0])) / 2).date())
    halves = [hist.point(d[d["day"] < mid]), hist.point(d[d["day"] >= mid])]
    legs = [bs["card_minus_persistence_pts"][0] > 0, bs["card_minus_base_rate_pts"][0] > 0,
            all(h["calls"] and h["correct_pct"] > h["persistence_pct"] and h["correct_pct"] > h["base_rate_pct"] for h in halves)]
    sc = bs["score_hi_minus_lo_pts"]
    o.num = {"legs": [bool(x) for x in legs], "score": bool(sc and sc[0] > 0), "calls": a["calls"]}
    o.say("%d calls graded by %s: correct %.2f%%, persistence %.2f%%, base rate %.2f%% (always \"%s\")" % (
        a["calls"], end, a["correct_pct"], a["persistence_pct"], a["base_rate_pct"], a["base_rate_class"]))
    for ok, text in zip(legs, ("1. card minus persistence, 95%% interval %+.2f to %+.2f points" % tuple(bs["card_minus_persistence_pts"]),
                               "2. card minus base rate, 95%% interval %+.2f to %+.2f points" % tuple(bs["card_minus_base_rate_pts"]),
                               "3. above both baselines in each half (split at %s)" % mid)):
        o.say("  %s  %s" % ("holds" if ok else "FAILS", text))
    o.say("the score, its own yes or no (calls at 50 or more are more often correct): %s" % ("yes" if o.num["score"] else "no"))
    o.say("only %d blocks of 20 daily bars: the intervals are rough" % bs["blocks"])
    return o.result("passes forward, all three legs" if all(legs) else "does NOT pass forward")


# =====================================================================================
# H172
# =====================================================================================
D12JUN = ms("2027-06-12")


def h172(src):
    """The registration asks for 30 closed trades a side and no days apart; a dial that never went below 1 is an answer."""
    o = Out("H172", "BTC and ETH: the confidence dial (m_dial_trail) against its twin without it (m_centred_trail), in R")
    DIAL, TWIN = "m_dial_trail", "m_centred_trail"
    starts = dict((a, src.first_bar(DIAL, a)) for a in CRYPTO)
    if None in starts.values():
        return [o.cannot("no first live bar of %s in the state (late_starts)" % DIAL)]
    dial, twin = [[t for t in src.trades(b, CRYPTO) if t["t_in"] >= starts[t["asset"]]] for b in (DIAL, TWIN)]
    counts = "closed trades %d and %d of 30" % (len(dial), len(twin))
    st, cut = due_at([nth_close(dial, NEED), nth_close(twin, NEED)], src.now, D12JUN)
    if st == "wait":
        return [o.not_due(counts, eta(min(len(dial), len(twin)), NEED, min(starts.values()), src.now) + ", 2027-06-12 at the latest")]
    rec = [src.book(DIAL, a).get("dial") or {} for a in CRYPTO]
    acted = sum(int(r.get("below_one") or 0) for r in rec)
    if all(r.get("sessions") for r in rec) and not acted:
        return [o.few("the dial never went below 1 (%s)" % counts, "the dial has not acted")]
    if st == "few":
        return [o.few(counts + " by 12 Jun 2027")]
    dial, twin = before(dial, cut), before(twin, cut)
    if any(t["r"] is None for t in dial + twin):
        return [o.cannot("a closed trade without R in %s or %s" % (DIAL, TWIN))]
    text, word = twin_words(daily_d(dial, twin, "r"), "R", "the dial is ahead", "the dial is behind")
    o.say("read at %s UTC: %s" % (utc(cut), text))
    twin_beside(o, ((DIAL, dial), (TWIN, twin)), CRYPTO, min(starts.values()), cut, "R", "r")
    n = sum(int(r.get("sessions") or 0) for r in rec)
    o.say("  sessions with the dial below 1 (its whole record): %s" % ("-" if not n else "%.0f%%" % (100.0 * acted / n)))
    return [o.result(word)]


# =====================================================================================
SECTIONS = (("H153", h153), ("H154", h154), ("H155", h155), ("H156", h156), ("H157", h157), ("H158", h158), ("H159", h159),
            ("H160", h160), ("H161", h161), ("H162", h162), ("H163", h163), ("H164", h164), ("H165", h165), ("H167", h167),
            ("H168", h168), ("H172", h172))


def run(src, only=None):
    """-> [Out]. A section that breaks says so and does not stop the others."""
    outs = []
    for hid, f in SECTIONS:
        if only and hid not in only:
            continue
        try:
            outs += f(src)
        except Exception as e:
            outs.append(Out(hid, "this section").cannot("the reader broke: %r" % e))
    return outs


def report(outs, now):
    L = ["Forward reads H153 to H165, H167, H168 and H172 at %s UTC (read only, paper; nothing here is a proven edge)" % utc(now)]
    for hid, _f2 in SECTIONS:
        mine = [o for o in outs if o.hid == hid]
        if not mine:
            continue
        L += ["", "## " + hid]
        if any(o.status != "not due" for o in mine):
            L += ["   HYPOTHESES.md:%d: %s" % q for q in QUOTES[hid]]
        for o in mine:
            L.append("- " + o.title)
            L += ["    " + x for x in o.lines]
    return "\n".join(L)


def main(argv=None):
    here, home = globals().get("__file__"), os.getcwd()
    if here and os.path.isfile(here):                                # through stdin there is no file: the current folder
        home = os.path.dirname(os.path.dirname(os.path.abspath(here)))
    ap = argparse.ArgumentParser(description="The forward reads H153 to H165, H167, H168 (read only)")
    ap.add_argument("--only", help="comma list, e.g. H154,H155")
    ap.add_argument("--root", default=home, help="the repo (default: this file's, or the current folder through stdin)")
    ap.add_argument("--live-dir", help="out/live")
    ap.add_argument("--state", help="data/shadow_state.json")
    ap.add_argument("--journal", help="the journal folder")
    ap.add_argument("--members", help="data/telegram_state.json (only its members' copy is read)")
    ap.add_argument("--signals", help="data/signals_log.jsonl")
    ap.add_argument("--fx-state", help="data/fx_majors_state.json")
    ap.add_argument("--h164-bands", help="research/out/h164_wallet_bands.json")
    ap.add_argument("--now", help="read as of this UTC moment, YYYY-MM-DD [HH:MM]")
    ap.add_argument("--write-h164-bands", metavar="FILE", help="write H164's quantiles (history only) to FILE and stop")
    a = ap.parse_args(argv)
    if a.write_h164_bands:
        with io.open(os.path.join(a.root, "research", "out", "h73_wallet_real_fees", "results.json"), encoding="utf-8") as fh:
            d = wallet_bands(json.load(fh))
        with io.open(a.write_h164_bands, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(d, indent=1) + "\n")
        print("written: %s" % a.write_h164_bands)
        return 0
    src = Src(a.root, a.live_dir, a.state, a.journal, ms(a.now) if a.now else None, a.members, a.signals, a.fx_state, a.h164_bands)
    print(report(run(src, set(a.only.split(",")) if a.only else None), src.now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
