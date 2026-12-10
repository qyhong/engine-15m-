# -*- coding: utf-8 -*-
"""fx_regime -- H168: the regime card of the six FX majors, its 0-100 core score and its graded record. PAPER ONLY.

Registered in research/HYPOTHESES.md (H168, 10 Dec 2026) before any number of it was computed. NOT passed: the card
says which regime a pair is in by the engine's own daily reading; whether that call is "correct" is a registered
question with a written rule (below), read on history by research/h168_fx_regime.py and forward by fx_majors.py.
Never a proven edge: a label that describes the past well may say nothing about the next month.

The readings are the engine's own, made with the engine's own functions on closed bars only (evidence.build_one's
lines, repeated here so that the card costs milliseconds and does not need the whole evidence frame;
tests/test_fx_majors.py compares the two):
    regime     indicators.regime_daily on the UTC daily bars of the 15m store (data.resample "1D"; an FX week has a
               short Sunday bar, as USDJPY's live reading has), handed to a 15m row by data.htf_on_15
    rg_er      the 20-bar efficiency ratio that label is made from
    vol_rank   (ATR14 of the 1h chart / close), percentile rank over the last 2,880 15m bars

ONE CALL PER CLOSED DAILY BAR D (constants fixed by H168, never tuned here):
    trend   "up"     regime TREND_UP or MOMENTUM_UP          (regime_trust's "trend" bucket, with its side)
            "down"   regime TREND_DOWN or MOMENTUM_DOWN
            "range"  regime RANGE or TRANSITION              (regime_trust's "range" bucket)
    vol     "high"   vol_rank at the day's last 15m close >= 0.5, else "low"   (regime_trust.VOL_SPLIT)
    score   0-100, how clearly the daily reading carries the trend label:
            TREND_*      50 + 50 x clip((er - 0.35) / 0.35, 0, 1)      MOMENTUM_*   100
            RANGE        50 + 50 x clip((0.20 - er) / 0.20, 0, 1)
            TRANSITION   50 x clip((0.35 - er) / 0.15, 0, 1)           (below 50: "range" only for want of a trend)
            (er = rg_er; 0.35 and 0.20 are regime_daily's own thresholds; no reading: score 0)

"CORRECT" (the trend label; horizon N = 20 daily bars): with c[k] the close of daily bar k,
    f = |c[D+N] - c[D]| / sum(|c[k] - c[k-1]|, k = D+1 .. D+N)       (the same efficiency ratio, on the NEXT 20 bars)
    realised = "up" when f >= 0.35 and c[D+N] > c[D]; "down" when f >= 0.35 and c[D+N] < c[D]; else "range"
    the call of bar D is correct when its trend label equals `realised`. It is graded only once bar D+N has CLOSED.
The vol label is graded for description only: realised "high" when vol_rank at the last 15m close of bar D+N >= 0.5.
Baselines for the trend label: PERSISTENCE (the realised regime of the 20 bars that just ended, c[D-N] .. c[D], said
again) and the BASE RATE (always the most frequent realised class of the calls being scored).
"""
import numpy as np
import pandas as pd

from . import data
from . import indicators as ind

HYPOTHESIS = "H168"
LABEL = "NOT passed, paper only"
HORIZON = 20                      # daily bars from the call to its grade
ER_TREND, ER_RANGE = 0.35, 0.20   # indicators.regime_daily's thresholds
VOL_SPLIT = 0.5                   # regime_trust.VOL_SPLIT
VOL_WINDOW = 2880                 # evidence.build_one's vol_rank window (15m bars)
UP_LABELS = ("TREND_UP", "MOMENTUM_UP")
DOWN_LABELS = ("TREND_DOWN", "MOMENTUM_DOWN")
RANGE_LABELS = ("RANGE", "TRANSITION")
TRENDS = ("up", "down", "range")
DAY_MS = 86400000


def trend_of(regime):
    """The engine's daily regime label -> "up" / "down" / "range", or None when there is no label."""
    if regime in UP_LABELS:
        return "up"
    if regime in DOWN_LABELS:
        return "down"
    if regime in RANGE_LABELS:
        return "range"
    return None


def score_of(regime, er):
    """The 0-100 core score of a call (module doc). -> int"""
    try:
        er = float(er)
    except (TypeError, ValueError):
        er = float("nan")
    if regime in ("MOMENTUM_UP", "MOMENTUM_DOWN"):
        return 100
    if er != er or trend_of(regime) is None:
        return 0
    if regime in ("TREND_UP", "TREND_DOWN"):
        s = 50.0 + 50.0 * min(max((er - ER_TREND) / ER_TREND, 0.0), 1.0)
    elif regime == "RANGE":
        s = 50.0 + 50.0 * min(max((ER_RANGE - er) / ER_RANGE, 0.0), 1.0)
    else:                                                          # TRANSITION
        s = 50.0 * min(max((ER_TREND - er) / (ER_TREND - ER_RANGE), 0.0), 1.0)
    return int(round(s))


def realised(c0, c1, path):
    """The realised regime of a run of daily closes: c0 the close before the run, c1 its last close, path = the sum
    of the absolute daily changes inside it. -> "up" / "down" / "range" """
    if not (path > 0):
        return "range"
    f = abs(c1 - c0) / path
    if f >= ER_TREND and c1 > c0:
        return "up"
    if f >= ER_TREND and c1 < c0:
        return "down"
    return "range"


def daily_table(df15, last_closed_ms=None):
    """Every CLOSED daily bar of a 15m frame with the card's readings as they were known at that bar's close.
    A daily bar counts as closed once the UTC day is over at `last_closed_ms` (default: the close of the frame's last
    15m bar), so the day still trading is never in the table.
    -> frame indexed by the daily bar's open time (UTC): close, regime, er, vol_rank, trend, vol, score"""
    d1 = data.resample(df15, "1D")
    end_ms = int(data.to_ms(df15.index)[-1]) + 900000 if last_closed_ms is None else int(last_closed_ms)
    d1 = d1[data.to_ms(d1.index) + DAY_MS <= end_ms]
    c = d1["close"]
    out = pd.DataFrame(index=d1.index)
    out["close"] = c
    out["regime"] = ind.regime_daily(d1)
    out["er"] = (c - c.shift(20)).abs() / c.diff().abs().rolling(20).sum().replace(0, np.nan)
    h1 = data.resample(df15, "1h")
    atr1h = data.htf_on_15(df15, "1h", ind.atr_wilder(h1))
    vr = (atr1h / df15["close"]).rolling(VOL_WINDOW).rank(pct=True)   # evidence.build_one's vol_rank, on the 15m rows
    day = vr.index.floor("D")
    out["vol_rank"] = vr.groupby(day).last().reindex(d1.index)        # the reading at the day's last 15m close
    out["trend"] = [trend_of(r) for r in out["regime"]]
    out["vol"] = [None if not (v == v) else ("high" if v >= VOL_SPLIT else "low") for v in out["vol_rank"]]
    out["score"] = [score_of(r, e) for r, e in zip(out["regime"], out["er"])]
    return out


def grade_table(tab, horizon=HORIZON):
    """The grades of every call of `tab` (daily_table) whose horizon has passed INSIDE the table, and the persistence
    baseline of every call. Row D is graded from rows D+1 .. D+horizon only; a call with fewer later rows stays
    ungraded (None). -> the table with: real (trend realised), ok (bool or None), real_vol, ok_vol, persist"""
    c = tab["close"].values.astype(float)
    n = len(c)
    step = np.abs(np.diff(c, prepend=np.nan))
    cs = np.nancumsum(step)
    real, pers, rvol = [None] * n, [None] * n, [None] * n
    vr = tab["vol_rank"].values.astype(float)
    for d in range(n):
        if d + horizon < n:
            real[d] = realised(c[d], c[d + horizon], cs[d + horizon] - cs[d])
            v = vr[d + horizon]
            rvol[d] = None if v != v else ("high" if v >= VOL_SPLIT else "low")
        if d - horizon >= 0:
            pers[d] = realised(c[d - horizon], c[d], cs[d] - cs[d - horizon])
    out = tab.copy()
    out["real"], out["persist"], out["real_vol"] = real, pers, rvol
    out["ok"] = [None if (r is None or _s(t) is None) else bool(r == t) for r, t in zip(real, out["trend"])]
    out["ok_vol"] = [None if (r is None or _s(v) is None) else bool(r == v) for r, v in zip(rvol, out["vol"])]
    return out


def _s(x):
    """A label read back from a frame: the string, or None (pandas may hand a missing label back as NaN)."""
    return x if isinstance(x, str) else None


def since_of(tab):
    """The first day of the unbroken run of the table's last (trend, vol) label -> "YYYY-MM-DD" or None."""
    if not len(tab):
        return None
    key = [(_s(a), _s(b)) for a, b in zip(tab["trend"], tab["vol"])]
    k = len(key) - 1
    while k > 0 and key[k - 1] == key[-1]:
        k -= 1
    return str(tab.index[k])[:10]


# ------------------------------------------------------------------ the forward record (fx_majors.py keeps it)
def new_calls(tab, record, start_day):
    """Append to `record` (a list of dicts, oldest first) one call per closed daily bar of `tab` from `start_day`
    ("YYYY-MM-DD") that is not in it yet and has a trend label. A call is written ONCE, from what its bar's close
    knew, and never changed afterwards (later bars cannot rewrite it). -> how many were added"""
    have = set(r["day"] for r in record)
    added = 0
    for ts, row in tab.iterrows():
        day = str(ts)[:10]
        if day < start_day or day in have or _s(row["trend"]) is None:
            continue
        record.append({"day": day, "trend": row["trend"], "vol": _s(row["vol"]), "score": int(row["score"]),
                       "regime": _s(row["regime"]), "close": float(row["close"]), "ok": None})
        added += 1
    record.sort(key=lambda r: r["day"])
    return added


def grade_calls(tab, record, horizon=HORIZON):
    """Grade the calls of `record` whose horizon has passed: bar D+horizon is in `tab` (closed). A call already graded
    is left as it is; a call whose day is missing from the table (the bars lost it) stays ungraded.
    -> how many were graded now"""
    g = grade_table(tab, horizon)
    by_day = dict((str(ts)[:10], i) for i, ts in enumerate(g.index))
    done = 0
    for r in record:
        if r.get("ok") is not None:
            continue
        i = by_day.get(r["day"])
        if i is None or _s(g["real"].iloc[i]) is None:
            continue
        r["real"] = g["real"].iloc[i]
        r["ok"] = bool(r["real"] == r["trend"])
        r["persist"] = _s(g["persist"].iloc[i])
        r["real_vol"] = _s(g["real_vol"].iloc[i])
        r["ok_vol"] = None if (r.get("vol") is None or r["real_vol"] is None) else bool(r["real_vol"] == r["vol"])
        r["graded_day"] = str(g.index[i + horizon])[:10]
        done += 1
    return done


def tally(record):
    """The running record of graded calls: correct % with n, both baselines over the SAME calls, the vol label's
    record (descriptive) and the calls still waiting. Percentages are None before the first grade."""
    graded = [r for r in record if r.get("ok") is not None]
    n = len(graded)
    pct = lambda k: None if not n else round(100.0 * k / n, 1)     # noqa: E731
    ok = sum(1 for r in graded if r["ok"])
    pers = [r for r in graded if r.get("persist") is not None]
    pk = sum(1 for r in pers if r["persist"] == r["real"])
    counts = dict((t, sum(1 for r in graded if r["real"] == t)) for t in TRENDS)
    base = max(counts.values()) if n else 0
    vol = [r for r in graded if r.get("ok_vol") is not None]
    return {"calls_scored": n, "calls_waiting": len(record) - n, "call_correct_pct": pct(ok),
            "persistence_pct": None if not pers else round(100.0 * pk / len(pers), 1), "persistence_n": len(pers),
            "base_rate_pct": pct(base), "base_rate_class": None if not n else max(TRENDS, key=lambda t: counts[t]),
            "vol_correct_pct": None if not vol else round(100.0 * sum(1 for r in vol if r["ok_vol"]) / len(vol), 1),
            "vol_scored": len(vol)}
