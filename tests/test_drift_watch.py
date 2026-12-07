# -*- coding: utf-8 -*-
"""The drift alarm (engine15/drift_watch.py): alert only, trail-era trades only, one card in, one card back."""
from engine15 import drift_watch as dw

BANDS = {"window": 4, "sum_r_p05": -2.0, "sum_r_p10": -1.0, "won_pct_p05": 25.0, "won_pct_p10": 50.0,
         "sum_r_median": 0.5, "won_pct_median": 50.0}


def doc(rs, since="2026-11-27T15:15:00Z", early=()):
    closed = [{"symbol": "BTCUSDT", "opened_utc": "2026-11-28T%02d:00:00Z" % k, "closed_utc": "2026-11-29T%02d:00:00Z" % k,
               "r": r} for k, r in enumerate(rs)]
    closed += [{"symbol": "ETHUSDT", "opened_utc": "2026-11-20T00:00:00Z", "closed_utc": "2026-11-21T00:00:00Z", "r": r}
               for r in early]                                        # before ETH's trail era: never counted
    return {"markets": [{"symbol": "BTCUSDT", "exit_rule": "trail", "exit_rule_from_utc": since},
                        {"symbol": "ETHUSDT", "exit_rule": "trail", "exit_rule_from_utc": "2026-12-03T09:00:00Z"}],
            "closed_setups": closed}


def test_too_few_trades_no_reading():
    assert dw.view(doc([-1, -1, -1]), BANDS) is None
    assert dw.update({}, doc([-1, -1, -1]), BANDS) == ({}, None)


def test_pre_trail_trades_are_ignored():
    assert len(dw.live_trades(doc([1, 1], early=[-5, -5, -5]))) == 2


def test_low_card_once_then_back_card():
    st, card = dw.update({}, doc([-1, -1, -1, 0.5]), BANDS)            # -2.5R, 25% won: below the 5th percentile
    assert st["low"] and "below its history" in card
    st, card = dw.update(st, doc([-1, -1, -1, 0.5, -0.1]), BANDS)       # still low: no second card
    assert st["low"] and card is None
    st, card = dw.update(st, doc([-1, -1, -1, 0.5, 0.2, 0.3, 0.2, 0.1]), BANDS)   # +0.8R, 100% won over the last 4
    assert not st["low"] and "back inside" in card


def test_gap_between_levels_keeps_the_alarm():
    st = {"low": True}
    st2, card = dw.update(st, doc([-0.5, -0.5, 0.2, -0.6]), BANDS)       # -1.4R: above p05, below p10
    assert st2["low"] and card is None


def test_bad_inputs_change_nothing():
    assert dw.update({"low": True}, None, BANDS) == ({"low": True}, None)
    assert dw.update({"low": True}, doc([-1] * 5), None) == ({"low": True}, None)
    assert dw.load_bands("no/such/file.json") is None


def test_shipped_bands_load():
    b = dw.load_bands()
    assert b and b["window"] == 20 and b["sum_r_p05"] < b["sum_r_p10"] < b["sum_r_median"]
