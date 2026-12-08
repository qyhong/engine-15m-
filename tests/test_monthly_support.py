# -*- coding: utf-8 -*-
"""think15-v5.2.16 (H141 F1 + F3; owner, 7 Dec 2026: "Make F1+F3 live"): BTC and ETH main books size by the stop and open
no short in the 3% band above a monthly moving average (engine15/monthly.py). No network.

    py -3 -m pytest tests/test_monthly_support.py -q
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from engine15 import backtest, live, monthly, policy  # noqa: E402
from engine15.config import CFG  # noqa: E402
from test_main_trail import LOSS, WAIT, WIN, _odds, _px  # noqa: E402


def _run(rows, cfg, strong, ms=None, lo=1, hi=None, state=None, unit=0.5):
    px = _px(rows)
    n = len(rows)
    z = np.zeros(n)
    aux = {"atr15": np.full(n, 0.2), "sw_lo": np.full(n, np.nan), "sw_hi": np.full(n, np.nan)}
    m = None
    if ms is not None:
        m = np.zeros(n, dtype=bool)
        for k in ms:
            m[k] = True
    return backtest.run_book(px, _odds(n, strong), z.astype(bool), z, np.full(n, unit), dict(cfg, htf_bias=False), lo,
                             hi or n, state=state, trail_aux=aux, msupport=m)


def test_only_btc_and_eth_and_the_version():
    assert CFG["version"] == "think15-v5.2.17"
    assert CFG["size_by_stop"] == ("BTCUSDT", "ETHUSDT") and CFG["monthly_support"] == ("BTCUSDT", "ETHUSDT")
    for a in ("BTCUSDT", "ETHUSDT"):
        c = live.asset_cfg(a, CFG)
        assert c["size_by_stop"] is True and c["monthly_support"] is True
    for a in ("XAUUSD", "XAGUSD", "WTI", "BRENT", "USDJPY", "SPX"):
        c = live.asset_cfg(a, CFG)
        assert c["size_by_stop"] is False and c["monthly_support"] is False


def test_size_by_stop_loses_about_two_percent():
    assert abs(backtest.size_by_stop(CFG, 100.0, 10.0) - 0.2) < 1e-12      # a 10% stop: 0.2x
    assert backtest.size_by_stop(CFG, 100.0, 1.0) == 1.0                   # a 1% stop: never above 1x
    assert backtest.size_by_stop(CFG, 100.0, float("nan")) == 1.0
    full = _run(WIN, WAIT, {1: 1})
    small = _run(WIN, dict(WAIT, size_by_stop=True), {1: 1})               # stop 2 x 0.5 = 1.0 on ~100: 1% -> 1x
    assert np.allclose(full["trades"].qty.values, small["trades"].qty.values)
    far_full = _run(WIN, WAIT, {1: 1}, unit=5.0)                            # stop 10 on ~100: 10% -> 0.2x
    far = _run(WIN, dict(WAIT, size_by_stop=True), {1: 1}, unit=5.0)
    q0, q1 = far_full["trades"].qty.values[0], far["trades"].qty.values[0]
    assert abs(q1 / q0 - 0.2) < 1e-9
    for v in (1, "yes", ("BTCUSDT",)):                                      # only exactly True
        b = _run(WIN, dict(WAIT, size_by_stop=v), {1: 1}, unit=5.0)
        assert b["trades"].qty.values[0] == q0


MS = dict(WAIT, monthly_support=True)


def test_no_new_short_in_the_band_above_a_monthly_average():
    b = _run(WIN, MS, {1: -1}, ms=[1])                                    # the short at bar 1 is not taken
    assert b["reason"][1] == "near_monthly_support" and b["held"][2] == 0
    c = _run(WIN, MS, {1: 1}, ms=[1])                                     # a long there is taken
    assert c["held"][2] == 1
    d = _run(WIN, MS, {1: -1}, ms=[])                                     # outside the band: the short is taken
    assert d["held"][2] == -1
    h = _run(LOSS[:3] + [(100, 100.1, 99.95, 100)] * 10, MS, {1: 1, 4: -1}, ms=[4])   # a held long: no flip short
    assert h["reason"][4] == "near_monthly_support_hold" and h["held"][5] == 1
    off = _run(WIN, MS, {1: -1}, ms=None)
    assert _run(WIN, WAIT, {1: -1}, ms=[1])["held"][2] == -1                # the key off: the band changes nothing    # no array: nothing changes
    assert off["held"][2] == -1


def test_resumes_exactly_across_any_cut():
    cfg = dict(WAIT, monthly_support=True, size_by_stop=True)
    whole = _run(WIN, cfg, {1: -1, 9: -1}, ms=[1, 2])
    for cut in range(2, len(WIN) - 1):
        a = _run(WIN, cfg, {1: -1, 9: -1}, ms=[1, 2], hi=cut)
        b = _run(WIN, cfg, {1: -1, 9: -1}, ms=[1, 2], lo=cut, state=a["state"])
        assert list(b["held"][cut:]) == list(whole["held"][cut:]), cut
        assert list(b["reason"][cut:]) == list(whole["reason"][cut:]), cut


def test_monthly_levels_read_only_closed_months():
    t = pd.date_range("2019-01-01", "2026-12-07", freq="1D", tz="UTC")
    c = np.linspace(4000, 50000, len(t))
    lv = monthly.levels_by_month(monthly.closes("BTCUSDT", t, c))
    c2 = c.copy()
    c2[t >= pd.Timestamp("2026-12-01", tz="UTC")] *= 3                      # the current month's own prices
    lv2 = monthly.levels_by_month(monthly.closes("BTCUSDT", t, c2))
    assert lv[2026 * 12 + 12] == lv2[2026 * 12 + 12]
    names = [nm for nm, _ in lv[2026 * 12 + 12]]
    assert "SMA100" in names and "EMA5" in names                            # BTC: history from 2011 makes 100 months
    mc = monthly.closes("BTCUSDT", t, c)
    assert mc.index[0] == pd.Timestamp("2011-08-01", tz="UTC") and mc.index[-1] == pd.Timestamp("2026-12-01", tz="UTC")
    eth = monthly.levels_by_month(monthly.closes("ETHUSDT", t, c))
    assert "SMA100" in [nm for nm, _ in eth[2026 * 12 + 12]]                 # ETH: from Aug 2017, 112 closed months


def test_near_support_and_describe():
    t = pd.date_range("2019-01-01", "2026-12-07", freq="1D", tz="UTC")
    c = np.full(len(t), 100.0)
    c[-1] = 101.0                                                           # 1% above a flat average of 100
    ns = monthly.near_support("ETHUSDT", t, c)
    assert bool(ns[-1]) is True
    d = monthly.describe("ETHUSDT", t, c)
    assert d["near_support"] is True and d["levels"][0]["dist_pct"] > 0
    c[-1] = 110.0
    assert bool(monthly.near_support("ETHUSDT", t, c)[-1]) is False


def test_sentences():
    from engine15 import journal
    e = {"action": policy.IDLE, "position": "FLAT", "edge_pts": -6.0, "risk": {"high": False}, "asset": "BTCUSDT",
         "reason": "near_monthly_support", "monthly": {"levels": [{"name": "SMA100", "price": 43181.0, "dist_pct": 2.1}],
                                                        "near_support": True}}
    s = journal._sentence(e, CFG)
    assert s.startswith("SIT OUT: SHORT leads, but price is within 3% above a monthly moving average (the 100-month SMA "
                        "at 43181, 2.1% below)")
    h = journal._sentence(dict(e, action=policy.HOLD, position="LONG", reason="near_monthly_support_hold"), CFG)
    assert h.startswith("HOLD LONG: the odds point to SHORT, but price is within 3% above a monthly moving average")
