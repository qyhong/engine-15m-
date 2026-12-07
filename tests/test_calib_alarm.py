# -*- coding: utf-8 -*-
"""The calibration alarm (telegram_notify.calib_alarm): two weekly "overconfident" reads in a row -> one card; "about
right" again -> one card; "too few" changes nothing."""
from engine15 import telegram_notify as tn


def res(**v):
    return {"markets": {a: {"verdict": w, "n": 400, "hit_pct": 41.0} for a, w in v.items()}}


def test_two_weeks_then_back():
    st, card = tn.calib_alarm({}, res(BTCUSDT="overconfident"))
    assert card is None and st["BTCUSDT"] == {"over": 1, "alarm": False}
    st, card = tn.calib_alarm(st, res(BTCUSDT="overconfident"))
    assert "overconfident for 2 weeks" in card and "41%" in card and st["BTCUSDT"]["alarm"]
    st, card = tn.calib_alarm(st, res(BTCUSDT="overconfident"))          # still: no second card
    assert card is None
    st, card = tn.calib_alarm(st, res(BTCUSDT="about right"))
    assert "about right again" in card and not st["BTCUSDT"]["alarm"]


def test_too_few_and_missing_change_nothing():
    st, _ = tn.calib_alarm({}, res(ETHUSDT="overconfident"))
    st2, card = tn.calib_alarm(st, res(ETHUSDT="too few"))
    assert card is None and st2["ETHUSDT"] == st["ETHUSDT"]
    st3, card = tn.calib_alarm(st2, res(BTCUSDT="about right"))          # ETH not in this read: kept
    assert card is None and st3["ETHUSDT"] == st["ETHUSDT"]


def test_one_good_week_resets_the_count():
    st, _ = tn.calib_alarm({}, res(XAUUSD="overconfident"))
    st, _ = tn.calib_alarm(st, res(XAUUSD="about right"))
    st, card = tn.calib_alarm(st, res(XAUUSD="overconfident"))
    assert card is None and st["XAUUSD"]["over"] == 1


def test_bad_input():
    assert tn.calib_alarm(None, None) == ({}, None)
