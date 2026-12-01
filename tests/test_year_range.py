# -*- coding: utf-8 -*-
"""H125 (engine15/year_range.py): the year-range card and its paper minds."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine15 import cards6, shadows, year_range as yr  # noqa: E402
from test_cards6 import planted_metals  # noqa: E402

DAY = 86400000
BAR = cards6.BAR_MS


def bars(n, start="2025-01-01"):
    t = pd.date_range(start, periods=n, freq="1h", tz="UTC")
    return t, np.asarray(t.as_unit("ms").asi8)


def test_near_the_low_only_and_not_in_the_first_year():
    t, ms = bars(24 * 500)
    c = np.full(len(t), 104.0)
    l = c - 4.0                                                    # the low is 100: 104 is 4% above it
    v, nl = yr.votes(ms, l, c, 0, len(t))
    assert not v[: 24 * 365 - 1].any() and (v[24 * 365 + 5:] == 1.0).all() and nl == int(v.sum())
    c[-1] = 111.0                                                  # 11% above the low: silent
    assert yr.votes(ms, l, c, 0, len(t))[0][-1] == 0.0
    c[-1] = 110.0                                                  # exactly 10%: speaks
    assert yr.votes(ms, l, c, 0, len(t))[0][-1] == 1.0
    c2 = np.full(len(t), 130.0)                                    # far above the low, next to a high: nothing near the high is read
    assert not yr.votes(ms, np.full(len(t), 100.0), c2, 0, len(t))[0].any()


def test_reads_only_the_last_365_days_and_only_closed_bars():
    t, ms = bars(24 * 800)
    rng = np.random.RandomState(2)
    c = 100 + np.cumsum(rng.normal(0, 0.3, len(t)))
    l = c - 1
    cut = len(t) - 300
    full = yr.votes(ms, l, c, cut - 200, len(t))[0]
    part = yr.votes(ms[:cut], l[:cut], c[:cut], cut - 200, cut)[0]
    assert np.array_equal(full[: cut - (cut - 200)], part)         # no look-ahead: a later bar changes nothing before it
    l2 = l.copy()                                                  # a low more than 365 days old does not count
    l2[: 24 * 100] -= 50.0
    assert np.array_equal(yr.votes(ms, l2, c, len(t) - 500, len(t))[0], yr.votes(ms, l, c, len(t) - 500, len(t))[0])


def test_a_full_vote_moves_the_lead_two_points_like_a_h122_card():
    live = np.array([[0.30, 0.35, 0.35]])
    out = cards6.mind_odds(live, {"yr": np.array([1.0])})
    assert abs((out[0, 1] - out[0, 2]) * 100 - 2.0) < 1e-9 and abs(out.sum() - 1) < 1e-12


def test_the_books_start_flat_and_change_nothing_else(monkeypatch):
    prep, assets = planted_metals()
    n = 1200
    monkeypatch.setattr(yr, "YEAR_MS", 5 * DAY)                    # the planted run is short: a 5-day "year" so the card speaks
    monkeypatch.setattr(yr, "BACK_MS", 10 * DAY)
    with_year = {"version": 1, "groups": {}, "books": {}}
    shadows.advance(prep, "metals", assets, n, with_year, start_lo=600)
    assert set(with_year["books"]["m_year"]) == set(assets) and "m_year_trail" not in with_year["books"]
    assert with_year["late_starts"]["m_year"][assets[0]]["yard"] == "b_targets"
    assert with_year["books"]["m_year"][assets[0]]["mind"]["spoke"][1] == n - 600
    saved = {k: v for k, v in shadows.MINDS.items()}
    try:
        for b in yr.BOOKS:
            shadows.MINDS.pop(b.NAME)
        without = {"version": 1, "groups": {}, "books": {}}
        shadows.advance(prep, "metals", assets, n, without, start_lo=600)
    finally:
        shadows.MINDS.clear()
        shadows.MINDS.update(saved)
    for nm, books in without["books"].items():
        assert with_year["books"][nm] == books, nm                 # every other book: unchanged


def test_m1_stops_a_mind_and_the_names_are_registered():
    assert [b.NAME for b in yr.BOOKS] == ["m_year", "m_year_trail"] and all(b.NAME in shadows.MINDS for b in yr.BOOKS)
    assert yr.BOOKS[1].assets == ("BTCUSDT", "ETHUSDT") and yr.BOOKS[1].rule == {"trail": True, "early": True}
    b = yr.BOOKS[0]
    sst = {"books": {"m_year": {"XAUUSD": {"stats": {"r_sum": -5.0}}}, "b_targets": {"XAUUSD": {"stats": {"r_sum": 3.0}}}},
           "late_starts": {"m_year": {"XAUUSD": {"yard_r_sum": 1.0, "own_r_sum": 0.0}}}, "year_range": {"stopped": {}}}
    b._kill(sst)
    assert sst["year_range"]["stopped"]["m_year"].startswith("M1")
    sst["year_range"]["stopped"] = {}
    sst["late_starts"]["m_year"]["XAUUSD"] = {"yard_r_sum": 1.0}          # no baseline yet (first step): nothing is stopped
    b._kill(sst)
    assert not sst["year_range"]["stopped"]


def test_a_book_run_in_two_steps_equals_one_long_step():
    from test_shadows import fake_prep
    prep = fake_prep()
    one, two = {"version": 1, "groups": {}, "books": {}}, {"version": 1, "groups": {}, "books": {}}
    shadows.advance(prep, "crypto", ["BTCUSDT"], 700, one, start_lo=100)
    shadows.advance(prep, "crypto", ["BTCUSDT"], 420, two, start_lo=100)
    shadows.advance(prep, "crypto", ["BTCUSDT"], 700, two)
    assert not two["year_range"]["stopped"]                                # no false M1 stop between the steps
    for nm in ("m_year", "m_year_trail"):
        assert one["books"][nm] == two["books"][nm], nm


def test_nothing_published_reads_it():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine15")
    for name in ("vault_feed.py", "setups.py", "setups_voice.py", "signals.py", "trail_preview.py"):
        with open(os.path.join(here, name), encoding="utf-8") as fh:
            assert "year_range" not in fh.read() and "m_year" not in open(os.path.join(here, name), encoding="utf-8").read(), name
