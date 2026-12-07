# -*- coding: utf-8 -*-
"""Monthly moving averages for BTC and ETH (think15-v5.2.16, H141; owner, 7 Dec 2026: "Important exponential or simple
moving average like 5,10,20,25,100,200 where can see btc 41-42k are key support on monthly time frame").

The averages: EMA and SMA of 5, 10, 20, 25, 50 and 100 monthly closes, for each month computed from the CLOSED months
before it only (the current month never reads itself). Closes: engine15/monthly_history.json before 2019 (BTC back to
2011 from Bitstamp, ETH from Binance's 2017 start), then the last 15-minute close of each month of the engine's own
bars. An average with too few months is left out (BTC's 200-month needs data from 2010; not computed).

near_support: True where the close sits between one of these averages and 3% above it. The main books of the markets
in CFG["monthly_support"] open no new short there (backtest.run_book, cfg["monthly_support"]).
"""
import json
import os

import numpy as np
import pandas as pd

MA_N = (5, 10, 20, 25, 50, 100)
BAND = 0.03
HISTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monthly_history.json")
_HIST = None


def _history(asset):
    global _HIST
    if _HIST is None:
        with open(HISTORY, encoding="utf-8") as f:
            _HIST = json.load(f)["months"]
    rows = _HIST.get(asset) or []
    return pd.Series([float(v) for _, v in rows], index=pd.to_datetime([k + "-01" for k, _ in rows], utc=True))


def closes(asset, times, close):
    """Monthly closes: the stored history before the first month of `times`, then the last close of each month."""
    own = pd.Series(np.asarray(close, dtype=float), index=times).resample("MS").last().dropna()
    h = _history(asset)
    if len(own):
        h = h[h.index < own.index[0]]
    return pd.concat([h, own]).sort_index()


def levels_by_month(mc):
    """{year * 12 + month: [(name, level), ...]} from the closed months before each month."""
    out = {}
    for k, m in enumerate(mc.index):
        c = mc.iloc[:k]
        lv = []
        for n in MA_N:
            if len(c) >= n:
                lv.append(("EMA%d" % n, float(c.ewm(span=n, adjust=False).mean().iloc[-1])))
                lv.append(("SMA%d" % n, float(c.rolling(n).mean().iloc[-1])))
        out[m.year * 12 + m.month] = lv
    nxt = (mc.index[-1].year * 12 + mc.index[-1].month + 1) if len(mc) else None
    if nxt is not None:                                          # the month after the last one seen (all closed)
        c = mc
        out[nxt] = [(nm, v) for n in MA_N if len(c) >= n for nm, v in
                    (("EMA%d" % n, float(c.ewm(span=n, adjust=False).mean().iloc[-1])),
                     ("SMA%d" % n, float(c.rolling(n).mean().iloc[-1])))]
    return out


def near_support(asset, times, close):
    """Per session: the close is between a monthly average and 3% above it."""
    close = np.asarray(close, dtype=float)
    lv = levels_by_month(closes(asset, times, close))
    mon = np.asarray(times.year * 12 + times.month)
    out = np.zeros(len(close), dtype=bool)
    for m in np.unique(mon):
        x = np.array([v for _, v in lv.get(int(m), [])])
        if not len(x):
            continue
        sel = np.flatnonzero(mon == m)
        c = close[sel][:, None]
        with np.errstate(invalid="ignore"):
            out[sel] = ((c >= x[None, :]) & (c <= x[None, :] * (1 + BAND))).any(axis=1)
    return out


def describe(asset, times, close):
    """The averages for the current month: [{"name", "price", "dist_pct"}], nearest first, and whether the close is in
    the 3% band above one of them."""
    close = np.asarray(close, dtype=float)
    lv = levels_by_month(closes(asset, times, close)).get(int(times[-1].year * 12 + times[-1].month), [])
    p = float(close[-1])
    rows = [{"name": nm, "price": round(v, 2), "dist_pct": round((p / v - 1) * 100, 2)} for nm, v in lv]
    rows.sort(key=lambda r: abs(r["dist_pct"]))
    return {"levels": rows, "near_support": any(0 <= r["dist_pct"] <= BAND * 100 for r in rows)}
