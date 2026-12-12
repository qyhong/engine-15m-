# -*- coding: utf-8 -*-
"""report_card: longs and shorts apart, how many independent bets, and the odds as published."""
import csv
import os

import numpy as np
import pandas as pd

from engine15 import export, labels, report_card as rc


def _trades(path, rows):
    with open(str(path), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["side", "pnl_usd", "time_in", "time_out"])
        w.writerows(rows)


def test_sides_split_every_book_and_count_a_trade_in_parts_once(tmp_path):
    _trades(tmp_path / "trades_SPX.csv", [(-1, 10, "a", "x"), (-1, 5, "a", "y"), (1, -3, "b", "y")])
    _trades(tmp_path / "shadow_trades_b_trail_BTCUSDT.csv", [(-1, 7, "a", "x")])
    _trades(tmp_path / "shadow_trades_b_trail_ETHUSDT.csv", [(-1, 2, "a", "x"), ("LONG", 1, "c", "x")])   # same time, other market
    pb = [{"book": "p3_orb", "status": "CLOSED", "side": 1, "pnl_usd": 4.0}, {"book": "p3_orb", "status": "OPEN", "side": 1, "pnl_usd": 9.0}]
    rows = dict((r["book"], r) for r in rc.sides(str(tmp_path), pb)["rows"])
    assert (rows["main"]["short"]["trades"], rows["main"]["short"]["net_usd"]) == (1, 15.0)
    assert (rows["main"]["long"]["trades"], rows["main"]["long"]["net_usd"]) == (1, -3.0)
    assert (rows["b_trail"]["short"]["trades"], rows["b_trail"]["long"]["trades"]) == (2, 1)
    assert rows["p3_orb"]["long"]["net_usd"] == 4.0 and rows["p3_orb"]["short"]["verdict"] == "no trades yet"


def _m(x):
    return dict(enumerate(np.asarray(x, float)))


def test_real_bets_one_when_all_move_as_one_and_n_when_unrelated():
    r = np.random.default_rng(1)
    x, y = r.normal(size=90), r.normal(size=90)
    one = rc.real_bets({"WTI": -1, "BRENT": -1}, {"WTI": _m(x), "BRENT": _m(2 * x)})
    assert one["bets"] == 1.0 and one["trades"] == 2 and one["closest_pairs"][0] == ["BRENT", "WTI", 1.0, True]
    y = y - x * np.dot(x - x.mean(), y - y.mean()) / np.dot(x - x.mean(), x - x.mean())          # no correlation at all
    assert rc.real_bets({"A": 1, "B": 1}, {"A": _m(x), "B": _m(y)})["bets"] == 2.0
    assert rc.real_bets({"A": 1, "B": -1}, {"A": _m(x), "B": _m(x)})["bets"] == 2.0              # they cancel: never above n
    assert rc.real_bets({"A": 1, "B": 1}, {"A": _m(x), "B": _m(x[:10])})["unknown_pairs"] == [["A", "B"]]
    assert rc.real_bets({"A": 0}, {}) is None


def test_daily_moves_skip_weekends_and_use_only_closed_bars():
    idx = pd.date_range("2026-11-02", "2026-12-12", freq="15min", tz="UTC", inclusive="left")
    ms = [int(t.timestamp() * 1000) for t in idx]
    close = np.exp(np.arange(len(ms)) * 1e-4)
    got = rc.daily_moves(ms, close)
    days = [pd.Timestamp(d, unit="D") for d in got]
    assert all(d.dayofweek < 5 for d in days) and len(days) == 29
    tue = [v for d, v in got.items() if pd.Timestamp(d, unit="D").dayofweek != 0]
    assert np.allclose(tue, 96e-4) and np.allclose([v for d, v in got.items() if pd.Timestamp(d, unit="D").dayofweek == 0], 288e-4)


def test_tail_closes_reads_only_what_it_needs(tmp_path):
    p = str(tmp_path / "x_15m.csv")
    with open(p, "w") as fh:
        fh.write("ts_ms,open,high,low,close,volume\n")
        for i in range(60000):
            fh.write("%d,1,1,1,%d,0\n" % (i * 900000, i))
    t, c = rc.tail_closes(p, 59000 * 900000)
    assert t[0] == 59000 * 900000 and c[0] == 59000 and len(t) == 1000
    t, c = rc.tail_closes(p, 0)
    assert len(t) == 60000 and c[0] == 0


def _entry(t, up, down, a="BTCUSDT"):
    return {"asset": a, "time": t, "odds": {"up": up, "down": down, "neither": 0.0}}


def test_published_odds_are_never_overwritten_and_old_rows_go(tmp_path):
    p = str(tmp_path / "published_crypto.csv")
    rc.note_published(p, [_entry("2026-11-01 00:15", .6, .4), _entry("2026-12-10 00:15", .45, .55)])
    rows = rc.note_published(p, [_entry("2026-12-10 00:15", .9, .1), _entry("2026-12-10 00:30", .5, .5)])
    assert rows == rc.read_published(p) and len(rows) == 2
    assert rows[("BTCUSDT", rc._ms("2026-12-10 00:15"))] == (.45, .55)


def test_grades_use_the_published_odds_and_count_like_the_page(tmp_path):
    times = pd.date_range("2026-12-10", periods=5, freq="15min", tz="UTC")                       # bar opens
    y = np.array([labels.DOWN, labels.UP, labels.NEITHER, labels.UP, labels.UNKNOWN])
    odds = np.array([[.40, .60, 0], [.40, .60, 0], [.50, .50, 0], [.52, .48, 0], [.9, .1, 0]])
    store = {"assets": ["BTCUSDT"], "times": times, "y": {"BTCUSDT": y}, "odds": {"BTCUSDT": odds[:, [2, 0, 1]]}}
    ent = [_entry((t + pd.Timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M"), o[0], o[1]) for t, o in zip(times, odds)]
    rows = rc.note_published(str(tmp_path / "p.csv"), ent)
    got = rc.grade_published(store, rows, 0, 5)
    assert got == {"right": 2, "wrong": 1, "neither": 1, "edge_calls": 2, "edge_right": 1}
    mine = export._learning(store, 0, 5)                                                         # same odds: same counts
    assert all(mine[k] == got[k] for k in got)
    assert rc.grade_published(store, {}, 0, 5)["right"] == 0


def test_the_window_is_calendar_days_not_stored_sessions():
    t = pd.date_range("2026-11-01", "2026-12-11", freq="15min", tz="UTC")
    t = t[t.dayofweek < 5]                                                                       # closed at weekends
    assert t[rc.days_back(t, 7)] == t[-1] - pd.Timedelta(days=7) + pd.Timedelta(minutes=15)
    assert rc.days_back(t, 7) > len(t) - 7 * 96 and rc.days_back(t, 400) == 0


def test_merge_sums_the_published_record_and_leaves_it_out_when_absent():
    L = dict(right=1, wrong=1, neither=0, edge_calls=0, edge_right=0)
    frag = lambda pub: {"assets": {}, "learning": dict({"last_7_days": L, "last_30_days": L, "trust": {}},   # noqa: E731
                                                       **({"as_published": {"last_7_days": L, "last_30_days": L}} if pub else {}))}
    page = export.merge({"crypto": frag(True), "fx": frag(True), "index": frag(False)}, ["crypto", "fx", "index"])
    assert page["learning"]["as_published"]["last_7_days"]["right"] == 2
    assert sorted(page["learning"]["as_published"]["last_30_days"]["by_market"]) == ["crypto", "fx"]
    assert "as_published" not in export.merge({"crypto": frag(False)}, ["crypto"])["learning"]
