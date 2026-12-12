# -*- coding: utf-8 -*-
"""H174's reader (research/h174_silent_cards.py) on made-up data. No network, no engine state.

    py -3 -m pytest -q -p no:cacheprovider tests/test_h174_silent_cards.py

Held here: a card that is not due prints its days and its date and no number; a due card passes only with p under
0.05 / 12 AND the same sign in both halves, whichever way it leans; the return starts one bar after the reading; a
read is made once; the live cards start at the first row the step wrote and the 1h forecast is carried 3 closes.
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h174_silent_cards as h  # noqa: E402

D0 = 20800                                                        # a UTC day number
DRAWS = 499                                                       # the smallest p is 0.002, under both lines


def closes(days, seed=1):
    t = np.arange(D0 * h.DAY, (D0 + days + 2) * h.DAY, h.BAR, dtype="int64")
    rng = np.random.default_rng(seed)
    return dict((c, pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.002, len(t)))), index=t)) for c in h.COINS)


def readings(px, days, weight):
    """A reading at every 4h mark = weight(day, of days) x the move that follows + noise of the move's own size."""
    rng, out = np.random.default_rng(2), {}
    for name, ms in h.HORIZONS:
        step = 4 * h.HOUR if name == "4h" else h.DAY
        t = np.arange(D0 * h.DAY, (D0 + days) * h.DAY, step, dtype="int64")
        w = np.array([weight(int(v // h.DAY) - D0, days) for v in t])
        out[name] = {}
        for c in h.COINS:
            y = np.log(px[c].reindex(t + h.BAR + ms).values / px[c].reindex(t + h.BAR).values)
            out[name][c] = dict(zip((int(v) for v in t), w * y + 0.3 * y.std() * rng.normal(size=len(t))))
    return out


def run(card, days, weight, reads=None):
    px = closes(days)
    return h.report(card, readings(px, days, weight), px, (D0 + days + 2) * h.DAY, reads=reads or {}, draws=DRAWS)


def test_not_due_prints_the_days_and_the_date_and_no_result(monkeypatch):
    monkeypatch.setattr(h, "grade", lambda *a, **k: pytest.fail("graded before it was due"))
    lines, res = run("book", 89, lambda d, n: 1.0)
    assert res is None
    assert lines == ["book: recorded 89 days, due on %s" % h.day_text(D0 + 90)]      # day 90 is graded a day later
    lines, res = run("liq", 30, lambda d, n: 1.0)
    assert res is None and lines[0].startswith("liq: recorded 30 days, due on about ") and len(lines) == 1


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_due_passes_on_either_side_and_needs_the_same_sign_in_both_halves(side):
    lines, res = run("book", 90, lambda d, n: side)
    for k in ("4h", "24h"):
        assert res[k]["passed"] and res[k]["p"] < h.LINE and np.sign(res[k]["R"]) == side
        assert min(side * v for v in res[k]["halves"]) > 0
    assert sum("PASSED H174's line" in s for s in lines) == 2
    # strong in the first half, weakly the other way in the second: p is under the line, the halves disagree
    lines, res = run("book", 90, lambda d, n: side if d < n / 2 else -0.3 * side)
    for k in ("4h", "24h"):
        assert res[k]["p"] < h.LINE and res[k]["halves"][0] * res[k]["halves"][1] < 0 and not res[k]["passed"]
    assert not any("PASSED" in s for s in lines)


def test_the_line_is_a_twelfth_of_five_percent():
    assert (h.TESTS, h.DRAWS, h.SEED) == (12, 10000, 174) and round(h.LINE, 4) == 0.0042
    for s in (0.2, -0.2):
        assert h.passes(0.0041, s, s) and not h.passes(0.0043, s, s) and not h.passes(0.03, s, s)
        assert not h.passes(0.0041, s, -s) and not h.passes(0.0041, s, 0.0)
    _lines, res = run("book", 90, lambda d, n: 0.0)               # noise alone
    assert not res["4h"]["passed"] and not res["24h"]["passed"]


def test_a_card_is_read_once_and_a_failed_one_again_at_twice_the_minimum_and_half_the_line(monkeypatch):
    lines, res = run("book", 100, lambda d, n: 1.0, reads={"book": ("2027-02-12", False)})
    assert res is None and lines == ["book: recorded 100 days, due on %s (second read)" % h.day_text(D0 + 180)]
    lines, res = run("book", 100, lambda d, n: 1.0, reads={"book": ("2027-02-12", True)})
    assert res is None and "no further read" in lines[0]
    lines, res = run("etf", 600, lambda d, n: 1.0, reads={"etf": ("2026-12-12", False)})
    assert res is None and "no further read" in lines[0]
    seen = []
    monkeypatch.setattr(h, "passes", lambda p, a, b, line: seen.append(line) or False)
    run("book", 180, lambda d, n: 1.0, reads={"book": ("2027-02-12", False)})
    assert seen == [h.LINE / 2] * 2


def test_the_return_starts_one_bar_after_the_reading_and_an_unfinished_one_is_not_graded():
    t = D0 * h.DAY
    px = pd.Series([1.0, 2.0, 3.0, 5.0], index=[t, t + h.BAR, t + h.BAR + 4 * h.HOUR, t + h.BAR + 24 * h.HOUR])
    px = dict((c, px) for c in h.COINS)
    rd = dict((c, {t: 0.5}) for c in h.COINS)
    days, x, y = h.table(rd, px, 4 * h.HOUR, t + h.BAR + 4 * h.HOUR)
    assert days == [D0] and x[0, 0, 0] == 0.5 and y[0, 0, 0] == pytest.approx(np.log(1.5))
    assert h.table(rd, px, 4 * h.HOUR, t + h.BAR + 4 * h.HOUR - 1)[0] == []


def test_ranks_and_correlation_with_ties_and_holes():
    assert list(h.ranks(np.array([5.0, 1.0, 5.0, 9.0]))) == [2.5, 1.0, 2.5, 4.0]
    x, y = np.array([1.0, 2.0, np.nan, 2.0, 4.0, 5.0]), np.array([2.0, 1.0, 9.0, 3.0, np.nan, 7.0])
    want = pd.Series([1.0, 2, 2, 5]).rank().corr(pd.Series([2.0, 1, 3, 7]).rank())
    assert h.spearman(x, y) == pytest.approx(want)


def test_the_live_cards_start_with_the_step_and_carry_the_hourly_forecast_three_closes(tmp_path):
    opens = np.arange(h.LIVE_FROM - 8 * h.BAR, h.LIVE_FROM + 40 * h.BAR, h.BAR, dtype="int64")
    f = pd.DataFrame({"ts_ms": opens, "kr_ret_1h_raw": np.nan, "ob_imb_2": 0.1, "news_score": 0.0})
    f.loc[f.ts_ms == h.LIVE_FROM - h.BAR, "kr_ret_1h_raw"] = 9.0  # a row filled in from the ledger: never graded
    mark = h.LIVE_FROM + 3 * h.HOUR                               # the 16:00 close
    f.loc[f.ts_ms == mark - 4 * h.BAR, "kr_ret_1h_raw"] = 0.02    # 3 closes before the mark's own row
    f.to_csv(tmp_path / "live_btcusdt.csv", index=False)
    got = h.live_readings(str(tmp_path), "BTCUSDT", opens, mark + 5 * h.HOUR)
    assert got["candle_forecast"]["4h"][mark] == 0.02
    assert np.isnan(got["candle_forecast"]["4h"][mark + 4 * h.HOUR])
    assert min(got["book"]["4h"]) == mark


def test_the_news_card_counts_only_from_its_fix(tmp_path):
    """H175: no score from before the tag fix is ever graded, the first one is the 00:00 UTC close of 13 Dec 2026."""
    first = int(pd.Timestamp("2026-12-13 00:00", tz="UTC").timestamp() * 1000)
    opens = np.arange(first - 2 * h.DAY, first + 2 * h.DAY, h.BAR, dtype="int64")
    pd.DataFrame({"ts_ms": opens, "kr_ret_1h_raw": 0.01, "ob_imb_2": 0.1,
                  "news_score": np.where(opens + h.BAR < first, 9.0, 0.2)}).to_csv(tmp_path / "live_btcusdt.csv", index=False)
    got = h.live_readings(str(tmp_path), "BTCUSDT", opens, first + 2 * h.DAY)
    for k in ("4h", "24h"):
        assert min(got["news"][k]) == first and set(got["news"][k].values()) == {0.2}
        assert min(t for t, v in got["book"][k].items() if v == 0.1) < first


def test_end_to_end_on_a_made_up_data_folder(tmp_path, capsys):
    """The source cards through the engine's own features(): the first 24h day, the etf's 12:00 closes, no result."""
    (tmp_path / "sources").mkdir()
    start = int(pd.Timestamp("2026-11-01", tz="UTC").timestamp() * 1000)
    t = np.arange(start, start + 40 * h.DAY, h.BAR, dtype="int64")
    rng = np.random.default_rng(3)
    for c in h.COINS:
        low = c.lower()
        pd.DataFrame({"ts_ms": t, "close": 100 * np.exp(np.cumsum(rng.normal(0, 0.002, len(t))))}).to_csv(tmp_path / (low + "_15m.csv"), index=False)
        pd.DataFrame({"ts_ms": t, "kr_ret_1h_raw": 0.01, "ob_imb_2": 0.1, "news_score": 0.1}).to_csv(tmp_path / ("live_%s.csv" % low), index=False)
        r = np.exp(rng.normal(0, 0.1, len(t)))
        pd.DataFrame({"ts_ms": t, "global_ls": r, "top_ls": r, "taker_buy": 1.0, "taker_sell": 1.0}).to_csv(tmp_path / "sources" / ("lsratio_%s.csv" % low), index=False)
        pd.DataFrame({"ts_ms": t, "oi": 1000 * r, "oi_value": 1.0}).to_csv(tmp_path / "sources" / ("liq_oi_%s.csv" % low), index=False)
    dates = pd.bdate_range("2026-11-02", "2026-12-08").strftime("%Y-%m-%d")
    for k in ("btc", "eth"):
        pd.DataFrame({"date": dates, "net_musd": rng.normal(0, 100, len(dates)), "n_funds": 9}).to_csv(tmp_path / "sources" / ("etf_%s.csv" % k), index=False)
    h.main(["--data-dir", str(tmp_path), "--now", "2026-12-11 00:30"])
    out = capsys.readouterr().out
    assert "lsratio: recorded 37 days, due on 2027-02-01" in out   # 3 Nov (the first 24h change) to 9 Dec
    assert "book: recorded 29 days, due on 2027-02-09" in out      # 11 Nov to 9 Dec
    assert "news: recorded 0 days, due on " in out                 # its count starts on 13 Dec (H175)
    assert "DUE" not in out and " p " not in out and "R " not in out
