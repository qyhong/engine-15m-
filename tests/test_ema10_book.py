# -*- coding: utf-8 -*-
"""H123's paper shadow b_trail_ema10: b_trail_setups plus run()'s key stop_ema10, its level from shadows.daily_ema10; reaches
nothing published. (The money-path golden tests pin b_targets and b_trail_setups; tests/test_stop_ema10.py pins the key.)"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine15 import setups, setups_voice, shadows, signals  # noqa: E402

BAR = 900000


def test_the_rule_is_the_trail_book_plus_the_key():
    e, base = shadows.CHALLENGERS["b_trail_ema10"], shadows.CHALLENGERS["b_trail_setups"]
    assert e["rule"] == dict(base["rule"], stop_ema10=True) and e["cfg"] == {}
    assert [k for k, v in shadows.CHALLENGERS.items() if v["rule"].get("stop_ema10")] == ["b_trail_ema10"]


def test_daily_ema10_uses_closed_days_only_and_seeds_with_the_mean():
    days = 30
    t = np.arange(days * 96, dtype=np.int64) * BAR
    c = np.repeat(np.arange(1.0, days + 1.0), 96)                   # day d (from 1) closes at d
    e = shadows.daily_ema10(t, c)
    assert np.isnan(e[: 10 * 96 - 1]).all()                          # ten days must have closed
    assert e[10 * 96 - 1] == np.mean(np.arange(1.0, 11.0))          # the session that closes day 10: the seed
    assert e[10 * 96] == e[10 * 96 - 1] and e[11 * 96 - 2] == e[10 * 96 - 1]   # inside day 11: not closed yet
    assert abs(e[11 * 96 - 1] - (11 * 2 / 11 + 5.5 * 9 / 11)) < 1e-12
    c2 = c.copy()
    c2[-50:] += 100.0                                               # a later bar changes nothing before its day closes
    k = (days - 1) * 96 - 1
    assert np.array_equal(shadows.daily_ema10(t, c2)[:k + 1], e[:k + 1], equal_nan=True)


def test_the_research_runner_has_the_same_level():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research"))
    import h123_full_replay as h
    rng = np.random.default_rng(3)
    t = np.arange(40 * 96, dtype=np.int64) * BAR + 7 * BAR
    c = 100 + np.cumsum(rng.normal(0, 1, len(t)))
    assert np.allclose(shadows.daily_ema10(t, c), h.daily_ema10(t, c), equal_nan=True)


def test_nothing_published_reads_it():
    assert "b_trail_ema10" not in setups_voice.BOOKS.values() and setups.BOOK == "b_targets" and signals.BOOK == "b_targets"
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine15")
    for name in ("vault_feed.py", "setups.py", "setups_voice.py", "signals.py", "trail_preview.py"):
        with open(os.path.join(here, name), encoding="utf-8") as fh:
            src = fh.read()
        assert "b_trail_ema10" not in src and "stop_ema10" not in src, name
