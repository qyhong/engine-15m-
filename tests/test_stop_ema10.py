# -*- coding: utf-8 -*-
"""H123: the rule key stop_ema10 of shadows.run (replay only; off for every book). Money-path golden tests pin the rest."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine15 import shadows  # noqa: E402
from engine15.config import CFG  # noqa: E402
from test_shadows import random_inputs  # noqa: E402

BASE = {"trail": True, "early": False}


def play(rule, ema, seed=5, n=900, state=None, hi=None, lo=0):
    px, odds, unit, shock, tide, bias, guard, aux = random_inputs(n=n, seed=seed)
    aux = dict(aux)
    aux["stop_ema10"] = ema if np.ndim(ema) else np.full(n, float(ema))
    cfg = dict(CFG, stop_units=2.0)
    cfg["fill_delay_bars"] = 0
    return shadows.run(px, odds, shock, tide, unit, cfg, lo, hi or n, state=state, bias=bias, guard=guard, rule=dict(rule), aux=aux,
                       times_ms=np.arange(n, dtype="int64") * 900000, row_of=lambda k: pd.Series(dtype=float))


def test_off_and_an_unset_level_are_the_same_book():
    nan = np.full(900, np.nan)
    a, b = play(BASE, nan), play(dict(BASE, stop_ema10=True), nan)
    assert list(a["trades"].columns) == list(b["trades"].columns)
    pd.testing.assert_frame_equal(a["trades"], b["trades"])
    assert np.allclose(a["equity"][1:], b["equity"][1:], equal_nan=True)
    assert "arm_d" not in a["state"] and b["state"]["arm_d"] is None
    off = play(dict(BASE, stop_ema10=False), nan)
    assert list(off["state"]) == list(a["state"])


def test_the_stop_goes_to_the_level_only_when_beyond_and_the_money_at_risk_stays():
    px, odds, unit, shock, tide, bias, guard, aux = random_inputs(n=900, seed=5)
    nan = np.full(900, np.nan)
    base = play(BASE, nan)["trades"]
    far = play(dict(BASE, stop_ema10=True), 1e9)["trades"]             # a level far above every price: beyond the shorts' stops
    b_sh = base[base["side"] == -1].iloc[0]
    f_sh = far[far["side"] == -1].iloc[0]
    assert f_sh["stop0"] == 1e9 and b_sh["stop0"] < 1e8
    assert abs(f_sh["qty"] * abs(f_sh["p_in"] - f_sh["stop0"]) - b_sh["qty"] * abs(b_sh["p_in"] - b_sh["stop0"])) < 1e-6 * b_sh["qty"] * b_sh["p_in"]
    b_lo = base[base["side"] == 1].iloc[0]
    assert (far[far["side"] == 1].iloc[0]["stop0"] == b_lo["stop0"])   # a level above price is not on a long's stop side
    near = play(dict(BASE, stop_ema10=True), np.full(900, np.nan))["trades"]
    pd.testing.assert_frame_equal(near, base)


def test_the_stop_is_never_nearer_than_the_original_and_the_trail_arms_at_the_original_distance():
    px, odds, unit, shock, tide, bias, guard, aux = random_inputs(n=900, seed=5)
    base = play(BASE, np.full(900, np.nan))["trades"]
    inside = play(dict(BASE, stop_ema10=True), px["close"])["trades"]   # the level sits inside every stop's distance: not beyond
    assert (inside["stop0"] == base["stop0"]).all()


def test_two_steps_equal_one_long_step():
    lvl = 100.0 + 40.0 * np.sin(np.arange(900) / 50.0)
    rule = dict(BASE, stop_ema10=True)
    one = play(rule, lvl)
    a = play(rule, lvl, hi=450)
    b = play(rule, lvl, lo=450, state=a["state"])
    got = pd.concat([a["trades"], b["trades"]], ignore_index=True)
    pd.testing.assert_frame_equal(got.drop(columns=["i_in", "i_out"]), one["trades"].drop(columns=["i_in", "i_out"]).reset_index(drop=True))
