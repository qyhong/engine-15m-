# -*- coding: utf-8 -*-
"""research/forward_reads_h153.py on made-up trades: the forward reads of H153 to H165, H167 and H168.

    py -3 -m pytest -q -p no:cacheprovider tests/test_forward_reads_h153.py

Held here, per section: while a read is not due it prints one line with a count and a date and nothing about a result;
once due the registered word comes out on both sides of each threshold; the read is frozen at its own moment; the words
of the registration the script quotes still stand in their block. No network, no engine state.
"""
import csv
import gzip
import json
import os
import re
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import forward_reads_h153 as f  # noqa: E402

DAY, BAR, ms = f.DAY, f.BAR, f.ms
COLS = ("t_in_ms,t_out_ms,side,p_in,p_out,why_in,why_out,pnl_pct,equity,qty,pnl_usd,fees_usd,stop0,risk_usd,r_mult,"
        "target_1,target_2,time_in,time_out").split(",")


class World(object):
    """A made-up box: out/live, the state and the journal in a temporary folder."""

    def __init__(self, tmp):
        self.dir, self.live, self.jdir = str(tmp), str(tmp / "live"), str(tmp / "journal")
        os.makedirs(self.live), os.makedirs(self.jdir)
        self.state, self.files, self.lines = {"books": {}, "late_starts": {}, "twin_main": {}, "groups": {}}, {}, {}

    def trade(self, book, asset, t_in, r=1.0, pnl=None, hold=DAY // 4, side=-1, p_in=100.0, dist=2.0, qty=10.0, why="STOP",
              equity=10000.0, fees=0.0, p_out=None, prefix="shadow_trades_"):
        pnl = r * 20.0 if pnl is None else pnl
        self.files.setdefault("%s%s%s.csv" % (prefix, book + "_" if book else "", asset), []).append(
            [t_in, t_in + hold, side, p_in, p_in if p_out is None else p_out, "ENTER", why, 0, equity + pnl, qty, pnl, fees,
             p_in - side * dist, dist * qty, r, "", "", f.utc(t_in), f.utc(t_in + hold)])

    def many(self, book, asset, n, start, step=DAY, r=1.0, **kw):
        for k in range(n):
            self.trade(book, asset, start + k * step, r=r(k) if callable(r) else r, **kw)

    def start(self, book, at, assets=f.MARKETS):
        for a in assets:
            self.state["late_starts"].setdefault(book, {})[a] = {"ms": at}

    def book(self, book, asset, **kw):
        self.state["books"].setdefault(book, {}).setdefault(asset, {}).update(kw)

    def journal(self, asset, close_ms, **kw):
        rec = dict({"edge_pts": 0.0, "htf_bias": 0, "tide": 0.0}, **kw)
        self.lines.setdefault(f.day_of(close_ms), []).append(dict({"asset": asset, "i": 1, "time": f.utc(close_ms)}, **rec))

    def src(self, now, **kw):
        for nm, rows in self.files.items():
            with open(os.path.join(self.live, nm), "w", newline="") as fh:
                csv.writer(fh).writerows([COLS] + rows)
        for k, (d, rows) in enumerate(sorted(self.lines.items())):   # every second day packed, as the box will have them
            text = "".join(json.dumps(x) + "\n" for x in rows)
            p = os.path.join(self.jdir, d + ".jsonl")
            if k % 2:
                with gzip.open(p + ".gz", "wt", encoding="utf-8") as fh:
                    fh.write(text)
            else:
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(text)
        sp = os.path.join(self.dir, "state.json")
        with open(sp, "w") as fh:
            json.dump(self.state, fh)
        return f.Src(ROOT, self.live, sp, self.jdir, now if isinstance(now, int) else ms(now), **kw)


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


RESULT = re.compile(r"VERDICT|ahead|behind|range|mean|net|[+-]\d+\.\d+|\d\$|\dR\b|holds|FAILS", re.I)


def silent(o):
    """A read that is not due says a count and a date, in one line, and nothing of a result."""
    assert o.status == "not due" and o.verdict is None and not o.num, o.lines
    assert len(o.lines) == 1 and o.lines[0].startswith("not due ("), o.lines
    assert not RESULT.search(o.lines[0]), o.lines


# ------------------------------------------------------------------ the frame
def test_the_quoted_words_still_stand_in_their_registration():
    text = open(os.path.join(ROOT, "research", "HYPOTHESES.md"), encoding="utf-8").read()
    blocks = dict((b.split(".")[0].split(" ")[0], b) for b in re.split(r"(?m)^## (?=H\d)", text)[1:])
    for hid, rows in f.QUOTES.items():
        for _line, words in rows:
            assert words in blocks[hid], (hid, words)
    assert set(f.QUOTES) == set(h for h, _f in f.SECTIONS) == set("H%d" % k for k in list(range(153, 166)) + [167, 168, 172])


def test_the_copied_numbers_are_the_engines_own():
    from engine15 import reports, shadows
    from engine15.config import CFG
    assert f.FILL_DELAY == CFG["fill_delay"] and f.T90 == reports.T90 and f.NEED == reports.MIN_TRADES
    assert f.FX_PAIRS == tuple(CFG["fx_majors"]["pairs"])
    for a, c in f.ENGINE_COST.items():
        assert shadows.asset_cfg(a, dict(CFG))["cost_side"] == c
    x = [3.0, -1.0, 2.5, -4.0, 1.0] * 8
    s, (m, lo, hi) = reports._stats(x), f.mean_range(x)
    assert [round(lo, 2), round(hi, 2)] == s["range90_usd"] and s["verdict"].startswith(f.verdict_word(len(x), lo, hi))
    pairs = [(v, "2027-01-%02d" % (1 + k // 4)) for k, v in enumerate(x)]
    _m, lo, hi = f.day_range(pairs)
    assert [round(lo, 2), round(hi, 2)] == reports.by_day(pairs)["range90_by_day_usd"]
    assert f.quantile([5, 1, 9, 2], 0.9) == pytest.approx(np.quantile([5, 1, 9, 2], 0.9))
    assert f.fall_r([(3, -2.0), (1, 1.0), (2, -1.0), (4, 0.5)]) == -3.0


def test_a_trade_closed_in_parts_counts_once_and_files_packed_or_plain_are_read(w):
    t = ms("2026-12-12")
    w.trade("b_x", "SPX", t, r=0.5, hold=DAY)
    w.trade("b_x", "SPX", t, r=1.0, hold=2 * DAY)
    for d in range(4):
        w.journal("BTCUSDT", t + d * DAY, edge_pts=float(d))
    s = w.src("2026-12-20")
    (x,) = s.trades("b_x")
    assert x["r"] == 1.5 and x["pnl"] == 30.0 and x["t_out"] == t + 2 * DAY
    assert [r["edge"] for _t, r in s.lines("BTCUSDT")] == [0.0, 1.0, 2.0, 3.0]


def test_the_deciding_close_is_the_last_line_at_the_entry_and_one_earlier_with_a_fill_delay(w):
    t = ms("2026-12-14 10:00")
    for k, e in ((-2, 1.0), (-1, 2.0), (0, 3.0), (1, 4.0)):
        for a in ("BTCUSDT", "XAUUSD"):
            w.journal(a, t + k * BAR, edge_pts=e)
    s = w.src("2026-12-20")
    assert s.deciding("BTCUSDT", t)["edge"] == 3.0 and s.deciding("XAUUSD", t)["edge"] == 2.0
    assert s.deciding("BTCUSDT", t + 5 * BAR) is None                # a missing line is never replaced by an older one


def test_nothing_is_due_in_december_and_nothing_but_counts_is_printed(w):
    t = ms("2026-11-23 01:00")
    for b in ("b_targets", "b_trend30", "b_wait_stop", "b_trail_setups", "b_trail_ema10"):
        w.start(b, t)
        w.many(b, "BTCUSDT", 15, t, r=5.0)
    for b in ("t_main_live", "t_main_no_ft", "t_main_no_ms", "m_centred_trail", "m_nocap_trail", "m_dial_trail"):
        w.start(b, ms("2026-12-10"))
        w.many(b, "BTCUSDT", 2, ms("2026-12-10"), r=5.0)
        w.many(b, "XAUUSD", 2, ms("2026-12-10"), r=5.0)
    s = w.src("2026-12-13")
    s.members_path, s.signals_path, s.fx_state_path = [os.path.join(w.dir, x) for x in ("m.json", "sig.jsonl", "fx.json")]
    json.dump({"members": {"since": "2026-12-08T05:49:11Z", "settled": [], "dd": {"cum": 0, "peak": 0, "n": 0}}}, open(s.members_path, "w"))
    json.dump({"regime": {"EURUSD": [{"day": "2026-12-10", "ok": None}]}}, open(s.fx_state_path, "w"))
    open(s.signals_path, "w").write(json.dumps({"ev": "signal", "k": 1, "t": "2026-11-18T01:00:00Z"}) + "\n")
    outs = [o for hid, fn in f.SECTIONS if hid != "H163" for o in fn(s)] + [f.h163_delay(s), f.h163_b(s), f.h163_c(s, lambda *_a: [])]
    for o in outs:
        silent(o)
    text = f.report(outs, s.now)
    assert "VERDICT" not in text and "HYPOTHESES.md:" not in text


# ------------------------------------------------------------------ H153
def coins153(signal, n=181 * 96, pad=2880, p=0.75, up=0.5, seed=0):
    """Two coins: 3-day blocks of one grade; the Lead names the right side with probability p (signal) or at random."""
    out = []
    for c in range(2):
        rng = np.random.default_rng(seed + c)
        N = n + pad
        truth = np.repeat(rng.random(N // 288 + 1) < up, 288)[:N]
        right = np.repeat(rng.random(N // 24 + 1) < (p if signal else 0.5), 24)[:N]
        call = np.where(right, truth, ~truth) if signal else np.repeat(rng.random(N // 24 + 1) < 0.5, 24)[:N]
        edge = np.where(call, 0.06, -0.06)
        edge[:pad] = np.nan
        out.append({"edge": edge, "y": np.where(truth, 1, 2).astype(np.int8), "res": np.full(N, 10, np.int32),
                    "close": np.where(np.arange(N) % 2 == 0, 100.0, 101.0), "lo": pad})
    return out


def test_h153_the_four_points_decide_and_a_one_sided_window_fails():
    good = f.h153_verdict(f.Out("H153", ""), coins153(True), draws=400)
    assert good.num["points"] == [True] * 4 and good.verdict == "Not luck forward, so far"
    luck = f.h153_verdict(f.Out("H153", ""), coins153(False), draws=400)
    assert not all(luck.num["points"]) and luck.verdict == "luck, or not shown, forward"
    one = coins153(True)
    for c in one:                                                    # no up call in the window
        c["edge"] = np.where(c["edge"] > 0, 0.01, c["edge"])
    o = f.h153_verdict(f.Out("H153", ""), one, draws=200)
    assert o.num["points"][0] is False and "one-sided window" in " ".join(o.lines)
    few = coins153(True)
    for c in few:
        c["edge"][c["lo"] + 400:] = 0.0
    assert f.h153_verdict(f.Out("H153", ""), few, draws=50).verdict == "too few to read"


def test_h153_the_march_look_is_a_count_only(w):
    for k, e in enumerate((5.0, 4.9, -7.0, -5.0)):
        w.journal("BTCUSDT", ms("2026-12-10") + k * BAR, edge_pts=e)
    (o,) = f.h153(w.src("2027-03-08"))
    assert o.status == "not due" and "3 strong calls so far (1 up, 2 down)" in o.lines[1] and o.verdict is None


# ------------------------------------------------------------------ H154, H155, H156
T10 = ms("2026-12-10 05:00")


def twins(w, on, off, assets, r_on, r_off, n_on=30, n_off=30, apart=10, fall=(-5.0, -5.0), start=T10, mark=None):
    """A pair of twins: n trades a side, one a day, marked days with the two in different positions on `apart` days."""
    for b, n, r in ((on, n_on, r_on), (off, n_off, r_off)):
        w.start(b, start, assets)
        w.many(b, assets[0], n, start, r=r)
    days = [f.day_of(start + k * DAY) for k in range(60)]
    for b in (on, off):
        w.book(b, assets[0], mark_ms=mark or start + 30 * DAY, twin={"sessions": 100, "flat": 10, "days": dict(
            (d, [1 if b == on and k < apart else 0, 10000.0]) for k, d in enumerate(days))})
    w.state["twin_main"] = dict((b, {"metals": {"worst_fall_pct": x}}) for b, x in zip((on, off), fall))


def noisy(m):
    return lambda k: m + (0.5 if k % 2 else -0.5)


ON, FT, MS = "t_main_live", "t_main_no_ft", "t_main_no_ms"


@pytest.mark.parametrize("r_on, r_off, fall, word", [
    (noisy(1.0), noisy(0.2), (-5.0, -5.0), "Ahead of its twin"),
    (noisy(1.0), noisy(0.2), (-10.0, -5.0), "Ahead of its twin"),            # exactly 5 points deeper: still inside
    (noisy(1.0), noisy(0.2), (-10.1, -5.0), "no difference shown"),          # the fall guard
    (noisy(0.2), noisy(1.0), (-5.0, -5.0), "Behind its twin"),
    (noisy(0.5), lambda k: 0.5 - (0.5 if k % 2 else -0.5), (-5.0, -5.0), "no difference shown")])
def test_h154_the_words(w, r_on, r_off, fall, word):
    twins(w, ON, FT, f.METALS, r_on, r_off, fall=fall)
    (o,) = f.h154(w.src("2027-01-10"))
    assert o.status == "due" and o.verdict == word


def test_h154_waits_for_30_on_both_sides_and_ten_days_apart_and_says_too_few_on_9_june(tmp_path):
    for k, kw in enumerate(({"n_off": 29}, {"apart": 9})):
        (tmp_path / str(k)).mkdir()
        w = World(tmp_path / str(k))
        twins(w, ON, FT, f.METALS, 1.0, 0.1, **kw)
        silent(f.h154(w.src("2027-01-10"))[0])
        silent(f.h154(w.src("2027-06-08 23:59"))[0])
        assert f.h154(w.src("2027-06-09"))[0].verdict == "too few to read"


def test_h154_is_frozen_at_the_first_midnight_and_refuses_a_fall_from_a_later_day(w):
    twins(w, ON, FT, f.METALS, noisy(1.0), noisy(0.2))
    last = T10 + 29 * DAY + DAY // 4                                 # the 30th close: 8 Jan 2027, 11:00
    silent(f.h154(w.src(last + BAR))[0])                             # reached today: the daily check is at midnight
    first = f.h154(w.src("2027-01-09 00:05"))[0]
    w.many(ON, "XAUUSD", 20, ms("2027-01-12"), r=-50.0)              # disasters after the read's moment change nothing
    assert f.h154(w.src("2027-01-20"))[0].lines[0] == first.lines[0]
    for b in (ON, FT):
        w.book(b, "XAUUSD", mark_ms=ms("2027-03-01"))
    o = f.h154(w.src("2027-03-01 01:00"))[0]
    assert o.status == "cannot be read" and "one running number" in o.lines[-1] and o.verdict is None


def test_h155_needs_twenty_decisions_held_back_and_f1_needs_five_points(w):
    twins(w, ON, MS, f.CRYPTO, noisy(1.0), noisy(0.2))
    tw = w.state["books"][ON]["BTCUSDT"]["twin"]
    tw["reasons"] = {"near_monthly_support": 19, "against_fast_trend": 50}
    for o in f.h155(w.src("2027-01-10")):
        silent(o)
    tw["reasons"]["near_monthly_support"] = 20
    a, b = f.h155(w.src("2027-01-10"))
    assert a.verdict == "ahead of its twin" and "NOTE" in a.lines[0]         # the 20th block's day is not recorded: said
    tw["reason_days"] = {"near_monthly_support": {"2026-12-20": 20}}         # if the engine ever keeps the days
    a, b = f.h155(w.src("2027-01-10"))
    assert a.verdict == "ahead of its twin" and "NOTE" not in " ".join(a.lines)
    assert b.verdict in ("size by the stop is better forward", "not better forward")


def f1(qty, pnls):
    return [{"pnl": p, "equity_before": 10000.0, "p_in": 100.0, "qty": qty, "t_out": k, "asset": "BTCUSDT"} for k, p in enumerate(pnls)]


def test_h155_f1_restates_each_trade_at_one_times_without_compounding():
    net, fall, net1, fall1 = f.size_rule(f1(50.0, [-600.0, 900.0]))          # carried at half size: 1x doubles both
    assert (net, net1) == (pytest.approx(300.0), pytest.approx(600.0))
    assert (fall, fall1) == (pytest.approx(-3.0), pytest.approx(-6.0))


@pytest.mark.parametrize("loss, gain, word", [(1000.0, 2000.0, "size by the stop is better forward"),     # 5 against 10 points
                                              (990.0, 2000.0, "not better forward"),                     # 4.95 shallower
                                              (1000.0, 900.0, "not better forward")])                    # net below zero
def test_h155_f1_both_sides_of_its_two_conditions(w, loss, gain, word):
    twins(w, ON, MS, f.CRYPTO, 0.0, 0.0)
    rows = w.files["shadow_trades_t_main_live_BTCUSDT.csv"]
    for r, pnl in zip(rows[:2], (-loss, gain)):
        r[COLS.index("pnl_usd")], r[COLS.index("equity")] = pnl, 10000.0 + pnl
    for r in rows:
        r[COLS.index("qty")] = 50.0
    w.state["books"][ON]["BTCUSDT"]["twin"]["reasons"] = {"near_monthly_support": 25}
    assert f.h155(w.src("2027-01-10"))[1].verdict == word


CAP, NO = "m_centred_trail", "m_nocap_trail"


def minds(w, r_cap, r_no, shift=DAY // 2, n=30, hold=DAY // 4):
    w.start(NO, T10, f.CRYPTO)
    w.trade(CAP, "BTCUSDT", T10 - DAY, r=-99.0)                      # before NO CAP's first bar: never paired
    w.many(CAP, "BTCUSDT", n, T10, r=r_cap, hold=hold)
    w.many(NO, "BTCUSDT", n, T10 + shift, r=r_no, hold=hold)         # held over midnight only when shifted


@pytest.mark.parametrize("a, b, word", [(noisy(1.0), noisy(0.2), "The cap is ahead of no cap"),
                                        (noisy(0.2), noisy(1.0), "the cap is behind no cap"),
                                        (noisy(0.5), lambda k: 0.5 - (0.5 if k % 2 else -0.5), "no difference shown")])
def test_h156_the_words_in_r(w, a, b, word):
    minds(w, a, b, shift=16 * 3600000)                               # NO CAP holds from 21:00 to 03:00: apart every night
    (o,) = f.h156(w.src("2027-01-12"))
    assert o.verdict == word and "99" not in " ".join(o.lines)


def test_h156_days_apart_are_rebuilt_from_the_trades_and_a_cap_that_never_acted_is_an_answer(w):
    minds(w, 1.0, 1.0, shift=0)
    s = w.src("2027-01-12")
    silent(f.h156(s)[0])
    assert f.apart_by_trades(s, (CAP, NO), f.CRYPTO, {"BTCUSDT": T10, "ETHUSDT": T10}) == []
    assert f.h156(w.src("2027-06-09"))[0].verdict == "the cap has not acted"
    w.trade(NO, "ETHUSDT", ms("2027-02-01"), hold=DAY)
    assert f.h156(w.src("2027-06-09"))[0].verdict == "too few to read"


# ------------------------------------------------------------------ H172
DIAL = "m_dial_trail"


def dialled(w, r_dial, r_twin, n=30, below=5):
    w.start(DIAL, T10, f.CRYPTO)
    w.trade(CAP, "BTCUSDT", T10 - DAY, r=-99.0)                      # before the dial's first bar: never paired
    w.many(DIAL, "BTCUSDT", n, T10, r=r_dial)
    w.many(CAP, "BTCUSDT", n, T10, r=r_twin)
    for a in f.CRYPTO:
        w.book(DIAL, a, dial={"sessions": 100, "below_one": below})


@pytest.mark.parametrize("a, b, word", [(noisy(1.0), 0.2, "the dial is ahead"), (noisy(0.2), 1.0, "the dial is behind"),
                                        (noisy(0.5), 0.5, "no difference shown")])
def test_h172_the_words(w, a, b, word):
    dialled(w, a, b)
    (o,) = f.h172(w.src("2027-01-12"))
    assert o.status == "due" and o.verdict == word and "99" not in " ".join(o.lines)


def test_h172_waits_for_30_a_side_then_12_june(w):
    dialled(w, noisy(1.0), 0.2, n=29)
    silent(f.h172(w.src("2027-01-12"))[0])
    silent(f.h172(w.src("2027-06-11"))[0])
    assert f.h172(w.src("2027-06-12"))[0].verdict == "too few to read"


def test_h172_a_dial_that_never_acted_is_an_answer(w):
    dialled(w, 1.0, 1.0, below=0)
    assert f.h172(w.src("2027-01-12"))[0].verdict == "the dial has not acted"


# ------------------------------------------------------------------ H157
def pair157(w, rule, base, n=30, other=0.0):
    t = ms("2026-11-23 10:00")
    for b, r in (("b_trend30", rule), ("b_wait_stop", lambda k: 0.0), ("b_targets", base)):
        w.many(b, "ETHUSDT", n, t, step=6 * DAY, r=r)
    w.trade("b_trend30", "WTI", t, r=other)


@pytest.mark.parametrize("rule, other, word", [(noisy(1.0), 0.0, "Holds forward"), (noisy(1.0), -99.0, "not shown forward"),
                                               (noisy(-1.0), 0.0, "Worse forward"), (noisy(0.0), 0.0, "not shown forward")])
def test_h157_the_words(w, rule, other, word):
    pair157(w, rule, lambda k: 0.0, other=other)
    a, b = f.h157(w.src("2027-05-24"))
    assert a.verdict == word and b.verdict == "not shown forward"


def test_h157_only_on_its_day_and_only_with_thirty(w):
    pair157(w, noisy(1.0), lambda k: 0.0, n=29)
    for o in f.h157(w.src("2027-05-23 23:59")):
        silent(o)
    assert [o.verdict for o in f.h157(w.src("2027-05-24"))] == ["too few to read"] * 2
    assert f.holm([0.02, 0.03]) == [0.04, 0.04] and f.holm([0.5, 0.01]) == [0.5, 0.02]


# ------------------------------------------------------------------ H158
T9 = ms("2026-12-10")


def longs(w, coin, rows, start=T9):
    """rows: [(live Lead, R)], a long a day in the trail book with its journal line."""
    for k, (lead, r) in enumerate(rows):
        t = start + k * DAY
        w.trade("b_trail_setups", coin, t, r=r, side=1)
        w.journal(coin, t, edge_pts=lead)


@pytest.mark.parametrize("jr, ur, word", [(0.1, -0.1, "Holds forward"), (0.1, 0.1, "not shown to hold forward"),
                                          (-0.1, -0.5, "not shown to hold forward")])
def test_h158_the_members_bar_must_make_money_and_beat_every_long(w, jr, ur, word):
    longs(w, "BTCUSDT", [x for _k in range(30) for x in ((5.1, jr), (5.0, ur))])     # 5.0 is not above 5.0
    o = f.h158(w.src("2027-03-01"))[0]
    assert o.num["n"] == 30 and o.verdict == word


def test_h158_29_joined_is_silent_then_too_few_at_the_cap(w):
    longs(w, "ETHUSDT", [(3.1, 1.0)] * 29)
    w.trade("b_trail_setups", "ETHUSDT", ms("2026-12-09 13:00"), r=50.0, side=1)     # opened before the registration
    w.trade("b_trail_setups", "ETHUSDT", ms("2027-02-01"), r=50.0, side=-1)          # a short
    outs = f.h158(w.src("2027-03-01"))
    for o in outs:
        silent(o)
    assert "29 of 30" in outs[1].lines[0]
    assert [o.verdict for o in f.h158(w.src("2027-12-09"))] == ["too few to read"] * 2 + ["no long rule shown to hold forward"]


def test_h158_h135_names_the_best_candidate(w):
    longs(w, "BTCUSDT", [(6.0, 1.0)] * 31)                           # every live rule holds; F adds nothing yet
    w.state["books"]["m_old_lead_trail"] = {"BTCUSDT": {"mind": {"setups": [
        {"t_in_ms": T9 + k * DAY, "t_out_ms": T9 + k * DAY + 1, "side": 1, "lead_pts": 2.5, "r": 2.0} for k in range(30)]}}}
    o = f.h158(w.src("2027-03-01"))[2]
    assert o.num["best"] in ("C", "E") and o.verdict == "H135's choice does not repeat: best forward = %s" % o.num["best"]
    w.state["books"] = {}
    longs(w, "ETHUSDT", [(3.5, -1.0)] * 5)                           # under F's ETH bar 4.0, over B's 3.0
    w.lines, keep = {}, w.lines
    for d, rows in keep.items():
        w.lines[d] = rows
    for k in range(30):                                              # BTC longs at a Lead of 1.5: F takes them, B does not
        w.trade("b_trail_setups", "BTCUSDT", T9 + k * DAY + DAY // 2, r=0.5, side=1)
        w.journal("BTCUSDT", T9 + k * DAY + DAY // 2, edge_pts=1.5)
    assert f.h158(w.src("2027-03-01"))[2].verdict == "H135's choice repeats forward"


# ------------------------------------------------------------------ H159
def metal_setups(w, p_out, n=30, side=-1, lead=-15.0):
    for k in range(n):
        t = T9 + k * DAY + 10 * 3600000
        w.trade("b_trail_setups", "XAUUSD", t, side=side, p_in=4000.0, dist=40.0, p_out=p_out)
        for j in (1, 0):                                             # the deciding line is the one before the last
            w.journal("XAUUSD", t - j * BAR, edge_pts=lead if j else 0.0)


@pytest.mark.parametrize("p_out, word", [(3991.0, "Holds forward"), (3994.0, "Does not hold forward"), (4010.0, "Does not hold forward")])
def test_h159_must_make_money_at_both_costs(w, p_out, word):         # 0.10% a side costs about 8 dollars, 0.05% about 4
    metal_setups(w, p_out)
    both, long_only = f.h159(w.src("2027-03-01"))
    assert both.num["n"] == 30 and both.verdict == word
    silent(long_only)


def test_h159_the_bar_is_the_top_tenth_of_the_past_year_and_29_is_silent(w):
    metal_setups(w, 3900.0, n=29)
    silent(f.h159(w.src("2027-03-01"))[0])
    rows, _lost, why = f.h159_rows(w.src("2027-03-01"))
    past = pd.read_csv(os.path.join(ROOT, "research", "out", "h130_metals_members", "trades_trail_XAUUSD.csv"))
    past = past[(past.t_in_ms >= rows[0]["t_in"] - 365 * DAY) & (past.t_in_ms < ms("2026-12-01"))]
    assert why is None and rows[0]["lead"] == 15.0 and rows[0]["bar"] == pytest.approx(past.lead_dir.quantile(0.9))
    assert f.h159(w.src("2027-12-09"))[0].verdict == "too few to read"
    w.lines = {}
    metal_setups(w, 3900.0, n=0)
    for k in range(40):                                              # a Lead near zero joins nothing
        w.journal("XAUUSD", T9 + k * DAY + 10 * 3600000 - BAR, edge_pts=-0.01)
        w.journal("XAUUSD", T9 + k * DAY + 10 * 3600000, edge_pts=-30.0)
    (tmp,) = [x for x in f.h159(w.src("2027-03-01"))[:1]]
    assert "0 of 30" in tmp.lines[0]


# ------------------------------------------------------------------ H160's dates
def test_h160_dates_and_the_300th_trade(w):
    w.many("b_targets", "BTCUSDT", 299, ms("2026-11-22 12:00"), step=DAY // 4, hold=BAR)
    g = f.h160_gate(w.src("2027-03-01"))
    assert all(why for _c, why in g.values()) and g["H81b"][1][0] == "299 of 300 closed b_targets trades"
    w.trade("b_targets", "BTCUSDT", ms("2027-02-20"), hold=BAR)
    w.trade("b_targets", "BTCUSDT", ms("2026-11-22 11:45"), hold=BAR)
    g = f.h160_gate(w.src("2027-05-22"))
    assert g["H81b"] == (ms("2027-02-21"), None) == g["H82b"] and g["H84"] == (ms("2027-05-22"), None) == g["H86"]
    assert g["H80"][1] and g["H83"][1] and g["H85"][1]
    assert f.h160_gate(w.src("2027-11-22"))["H80"][0] == ms("2027-11-22")


# ------------------------------------------------------------------ H161
def test_h161_the_year_beside_the_band(w):
    q = f.results(w.src("2026-12-12"), "H87")["current"]["pooled_all"]["block3"]["sum12_q"]
    for b, r in (("b_targets", q[4] + 1), ("b_trend30", 0.0), ("b_wait_stop", -500.0)):
        w.start(b, ms("2026-11-22 12:30"))
        w.trade(b, "WTI", ms("2027-02-01"), r=r)
    w.trade("b_targets", "WTI", ms("2026-12-01"), r=0.0)
    silent(f.h161_year(w.src("2027-11-21 23:59")))
    v = f.h161_year(w.src("2027-11-22")).verdict
    assert "b_targets, eight markets: above history's range" in v and "b_targets, BTC+ETH: inside" in v
    assert "b_trend30, eight markets: inside" in v and "b_wait_stop, eight markets: below" in v


@pytest.mark.parametrize("r, word", [(noisy(1.0), "covers the member's fee forward"), (noisy(-1.0), "does not cover it"), (lambda k: 0.5 if (k // 2) % 2 else -0.5, "undecided")])
def test_h161_the_members_fee(w, r, word):
    fee = lambda _s: dict((a, 0.001) for a in f.MARKETS)             # noqa: E731
    for b in ("b_targets", "b_trend30", "b_wait_stop", "b_trail_setups"):
        w.many(b, "BTCUSDT", 100, ms("2026-11-23"), step=DAY // 2, r=r, hold=BAR, fees=2.0)
    w.many("b_targets", "WTI", 199, ms("2026-11-23"), step=DAY // 4, r=0.0, hold=BAR)
    silent(f.h161_fee(w.src("2027-02-01"), fee))
    w.trade("b_targets", "WTI", ms("2027-01-25"), hold=BAR)
    o = f.h161_fee(w.src("2027-02-01"), fee)
    assert "b_targets: " + word in o.verdict


def test_h161_the_fee_arithmetic_is_h88s():
    t = {"r": 0.5, "fees": 4.0, "risk": 20.0, "p_in": 100.0, "stop0": 98.0}
    assert f.at_cost(t, 0.001, 0.001) == pytest.approx(0.5)          # its own fee gives its own R back
    assert f.at_cost(t, 0.001, 0.0) == pytest.approx(0.7) and f.at_cost(t, 0.001, 0.0005, 0.0002) == pytest.approx(0.59)


@pytest.mark.parametrize("r, word", [(noisy(1.0), "a positive year"), (noisy(-1.0), "a negative year"), (noisy(0.0), "a year that cannot be told from zero")])
def test_h161_calendar_2027(w, r, word):
    for b in ("b_targets", "b_trend30", "b_wait_stop"):
        w.many(b, "BTCUSDT", 180, ms("2027-01-02"), step=2 * DAY, r=r, hold=BAR)
    silent(f.h161_2027(w.src("2028-01-02")))
    assert "b_targets, eight markets: 2027 is " + word in f.h161_2027(w.src("2028-01-03")).verdict


# ------------------------------------------------------------------ H162
def cards_world(w, close, twin_voter=False):
    rng = np.random.default_rng(3)
    for _g, aa in f.H54_GROUPS:
        for a in aa:
            for k in range(60):
                x, y, z = rng.normal(size=3)
                row = [("meanrev", x, 0.1), ("stochrsi", x + (0.3 if close else 3.0) * y, 0.0), ("momentum", z, 0.2),
                       ("flow", z + 0.2 * y, 0.2 if twin_voter else 0.0), ("owner", z, 0.1)]
                w.journal(a, ms("2026-12-01") + k * BAR, voices=[
                    {"voice": v, "title": "x [y]".replace("]", ")"), "up": round(0.4 + p / 100, 5), "down": 0.4, "trust": t, "pull_pts": 0.0} for v, p, t in row])


def talk(_src, _a, voices, closes):
    return dict((v, np.ones(len(closes), bool)) for v in voices)


@pytest.mark.parametrize("close, twin, one, two", [(True, False, "The near-duplicates repeat forward", "Still no duplicates"),
                                                   (False, True, "do not repeat: meanrev with stochrsi", "duplicates: flow with momentum")])
def test_h162_the_two_lines(w, close, twin, one, two):
    cards_world(w, close, twin)
    for o in f.h162(w.src("2027-05-16 23:59"), talk, 50):
        silent(o)
    a, b = f.h162(w.src("2027-05-17"), talk, 50)
    assert a.verdict == one and b.verdict.startswith(two) and "owner" not in b.verdict
    c = f.h162(w.src("2027-05-17"), lambda *_a: None, 50)
    assert [o.status for o in c] == ["cannot be read"] * 2


# ------------------------------------------------------------------ H163
def frame(t0, n, close):
    ix = pd.date_range(pd.Timestamp(t0, unit="ms", tz="UTC"), periods=n, freq="15min")
    return pd.DataFrame(dict((c, np.asarray(close, float)) for c in ("open", "high", "low", "close")), index=ix)


@pytest.mark.parametrize("nxt, word", [(lambda k: 100.0 + (0.3 if k % 2 else -0.3), "agrees with history"),
                                       (lambda k: 99.8, "differs: the delay cost 0.200%"),
                                       (lambda k: 100.2, "differs: the delay saved 0.200%"),
                                       (lambda k: 100.0 + (3.0 if k % 2 else -3.3), "differs: the delay cost 0.150%")])
def test_h163_the_delay(w, monkeypatch, nxt, word):
    t = ms("2026-11-23")                                             # shorts at 100: a lower next open costs
    w.many("b_targets", "BTCUSDT", 100, t, r=0.0)
    px = np.full(140 * 96, 100.0)
    for k in range(100):
        px[k * 96 + 1] = nxt(k)
    monkeypatch.setattr(f.Src, "bars", lambda self, a: frame(t, len(px), px))
    silent(f.h163_delay(w.src(t + 99 * DAY)))
    assert f.h163_delay(w.src("2027-03-10")).verdict == word


def cells(n_right, readable=10, n=30):
    out = {}
    for k, (c, s) in enumerate(f.CELLS):
        out[c] = [0.1 * (s if k < n_right else -s)] * (n if k < readable else 29)
    return out


@pytest.mark.parametrize("right, readable, word", [
    (8, 10, "the post-mortem repeats forward"), (7, 10, "mixed"), (6, 10, "mixed"), (5, 10, "does not repeat"),
    (7, 9, "the post-mortem repeats forward"), (6, 9, "mixed"), (4, 9, "does not repeat"),
    (7, 8, "the post-mortem repeats forward"), (6, 8, "mixed"), (4, 8, "does not repeat"),
    (6, 7, "the post-mortem repeats forward"), (5, 7, "mixed"), (3, 7, "does not repeat"),
    (6, 6, "the post-mortem repeats forward"), (5, 6, "mixed"), (3, 6, "does not repeat"), (5, 5, "too few")])
def test_h163_the_line_over_the_cells(right, readable, word):
    assert f.cells_word(cells(right, readable))[0] == word


def test_h163_each_trade_lands_in_its_cells(w):
    t = ms("2026-11-23 10:00")
    w.trade("b_targets", "USDJPY", t, r=-1.0, side=1, dist=0.3, why="STOP")                  # tightest third, with nothing
    w.trade("b_targets", "USDJPY", t + DAY, r=2.0, side=-1, dist=0.4, why="T1+STOP_BE")      # middle; after a stop, other side
    w.trade("b_targets", "USDJPY", t + 2 * DAY, r=3.0, side=1, dist=0.6)                     # widest; the stop before was at entry
    w.journal("USDJPY", t, htf_bias=1, tide=-0.4)
    w.journal("USDJPY", t + DAY, htf_bias=-1, tide=-0.4)
    w.journal("USDJPY", t + 2 * DAY, htf_bias=0, tide=0.2)
    s = w.src("2026-12-12")
    c, on_cut, lost = f.h163_cells(s, s.trades("b_targets"), s.trades("b_targets"), lambda a, x: 0.05)
    assert (on_cut, lost) == (0, 0)
    assert c == {"long": [-1.0, 3.0], "short": [2.0], "with the 30-day move": [-1.0, 3.0], "against the 30-day move": [2.0],
                 "higher-timeframe bias with": [-1.0, 2.0], "tide with": [2.0, 3.0], "stop tightest third": [-1.0],
                 "stop middle third": [2.0], "stop widest third": [3.0], "after a stop, the other side": [2.0]}


def test_h163_the_30_day_move_is_read_at_the_deciding_bar(w, monkeypatch):
    t0 = ms("2026-10-01")
    monkeypatch.setattr(f.Src, "bars", lambda self, a: frame(t0, 60 * 96, 100.0 + np.arange(60 * 96)))
    mv = f.mover(w.src("2026-12-12"))
    i = 40 * 96                                                      # the entry bar: decided on bar i-1, one earlier on gold
    c = lambda k: 100.0 + k                                          # noqa: E731
    assert mv("BTCUSDT", t0 + i * BAR) == pytest.approx(c(i - 1) / c(i - 1 - 2880) - 1)
    assert mv("XAUUSD", t0 + i * BAR) == pytest.approx(c(i - 2) / c(i - 2 - 2880) - 1)
    assert mv("BTCUSDT", t0 + 10 * 96 * BAR) is None


def test_h163_part_b_waits_for_300(w):
    w.many("b_targets", "USDJPY", 299, ms("2026-11-23"), step=DAY // 4, hold=BAR, dist=0.4)
    silent(f.h163_b(w.src("2027-03-01"), lambda a, x: 0.01))
    w.trade("b_targets", "USDJPY", ms("2027-02-20"), hold=BAR, dist=0.4)
    assert f.h163_b(w.src("2027-03-01"), lambda a, x: 0.01).verdict == "too few"      # two or three readable cells only


def test_h163_episodes_are_h66s():
    import h66_turns_and_rallies as h66
    rng = np.random.default_rng(5)
    c = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.006, 4000)))
    i_in = np.arange(10, 3900, 60)
    side = np.where(rng.random(len(i_in)) < 0.7, -1, 1)
    held = np.zeros(4000, int)
    for i, s in zip(i_in, side):
        held[i:i + 50] = s
    eq = 10000.0 + np.cumsum(rng.normal(0, 30, 4000))
    times = pd.date_range("2026-11-23", periods=4000, freq="15min", tz="UTC")
    book = {"held": held, "equity": eq, "trades": pd.DataFrame({"i_in": i_in, "i_out": i_in + 50, "side": side, "why_out": "STOP", "r_mult": 0.0})}
    theirs = h66.episodes(book, {"close": c}, times, 5, 4000, -1, 0.05)
    mine = f.episodes(list(range(4000)), c, held, eq, 5, 4000, i_in[side == 1])
    assert len(mine) == len(theirs) > 3
    assert [(m[1], m[2]) for m in mine] == [(t["book_pct"] < 0, t["hours_to_other_side"] is not None) for t in theirs]


@pytest.mark.parametrize("lost, turned, word", [(23, 14, "repeats forward"), (22, 14, "does not repeat"), (23, 15, "does not repeat")])
def test_h163_the_rallies(w, lost, turned, word):                    # 75% of 30 is 22.5; half is 15
    eps = [(ms("2027-01-01") + k * DAY, k < lost, k < turned) for k in range(30)]
    s = w.src("2027-02-01")
    silent(f.h163_c(s, lambda *_a: eps[:29]))
    assert f.h163_c(s, lambda *_a: eps).verdict == word
    assert f.h163_c(w.src("2027-11-22"), lambda *_a: eps[:29]).verdict == "too few"


def test_h163_a_book_is_marked_at_one_times_from_its_trades(w, monkeypatch):
    t0 = ms("2026-11-20")
    n = 20 * 96
    px = np.full(n, 100.0)
    a = 5 * 96
    px[a + 10:] = 106.0                                              # a 6% jump while short
    monkeypatch.setattr(f.Src, "bars", lambda self, sym: frame(t0, n, px))
    w.trade("b_targets", "BTCUSDT", t0 + a * BAR, side=-1, hold=20 * BAR, dist=5.0, p_out=106.0, why="FLIP")
    w.trade("b_targets", "BTCUSDT", t0 + (a + 20) * BAR, side=1, hold=50 * BAR, dist=5.0, p_in=106.0, p_out=106.0, why="FLIP")
    (e,) = f.book_episodes(w.src(t0 + n * BAR), "b_targets", f.H160_FROM)
    assert e == (t0 + (a + 96) * BAR, True, True)


# ------------------------------------------------------------------ H164
def test_h164_the_bands_are_the_ones_on_file():
    h73 = json.load(open(os.path.join(ROOT, "research", "out", "h73_wallet_real_fees", "results.json")))
    assert f.wallet_bands(h73) == json.load(open(os.path.join(ROOT, "research", "out", "h164_wallet_bands.json")))


@pytest.mark.parametrize("gain, word", [(0.0, "inside history's range"), (-99.0, "below it"), (900.0, "above it")])
def test_h164_the_wallet_beside_its_band(w, gain, word):
    s = w.src("2027-06-01")
    silent(f.h164_a(w.src("2027-05-31 23:59"), None))
    s.now = ms("2027-06-01")
    o = f.h164_a(s, lambda *_a: (gain, 12))
    assert o.verdict.count(word) == 3
    s.bands_path = os.path.join(w.dir, "nothing.json")
    assert f.h164_a(s, lambda *_a: (gain, 12)).status == "cannot be read"


def members(w, rs, drop=0, worst=None, now="2027-12-08"):
    cum = peak = 0.0
    for r in rs:
        cum += r
        peak = max(peak, cum)
    dd = {"cum": cum, "peak": peak, "n": len(rs)}
    if worst is not None:
        dd["worst"] = worst
    rows = [{"closed_utc": f.utc(ms("2026-12-20") + k * DAY).replace(" ", "T") + ":00Z", "r": r, "joined": True} for k, r in enumerate(rs)]
    p = os.path.join(w.dir, "members.json")
    json.dump({"members": {"since": "2026-12-08T05:49:11Z", "settled": rows[drop:], "dd": dd}}, open(p, "w"))
    return f.h164_b(w.src(now, members=p))


def test_h164_the_crash_test_lines(w):
    ok = [5.0] * 4 + [-5.0] * 2 + [0.1] * 24                          # worst fall 10R, sum +12.4R
    one, two = members(w, ok)
    assert one.status == "not due" and two.verdict == "not contradicted"
    assert members(w, [-5.0, -5.0] + [0.1] * 28)[1].verdict == "not contradicted"
    assert members(w, [0.1] * 30)[1].verdict == "the worst fall is below the band"
    assert members(w, [-19.0] + [1.0] * 29)[1].verdict == "the worst fall is above the band"
    assert members(w, [-5.0] + [1.5] * 29)[1].verdict == "the sum is above the band"
    assert members(w, [-9.0] + [0.0] * 29)[1].verdict == "the sum is below the band"
    assert members(w, ok[:29])[1].verdict == "too few trades for a year like history's"
    assert members(w, [-25.0] + [1.0] * 5, now="2027-01-10")[0].verdict is None
    assert "understated" in members(w, [-25.1] + [1.0] * 5, now="2027-01-10")[0].verdict
    for o in members(w, ok, now="2027-03-01"):
        assert o.status == "not due"


def test_h164_says_so_when_the_worst_fall_is_lost(w):
    ok = [5.0] * 4 + [-5.0] * 2 + [0.1] * 24
    one, two = members(w, ok, drop=10)                               # the 300 kept no longer reach back to the start
    assert one.status == two.status == "cannot be read" and "drawdown_update" in two.lines[0]
    one, two = members(w, ok, drop=10, worst=10.0)                   # once the engine keeps it
    assert one.status == "not due" and two.verdict == "not contradicted"


# ------------------------------------------------------------------ H165
def sixty(w, r, base, n=60):
    t = ms("2026-11-22 12:30")
    w.start("b_trend30", t)
    w.many("b_trend30", "BTCUSDT", n, t, step=DAY // 2, r=r, hold=BAR)
    w.trade("b_targets", "BTCUSDT", t - DAY, pnl=1e6, hold=2 * DAY)  # opened before the book's first bar: not "same days"
    w.many("b_targets", "BTCUSDT", 10, t, pnl=base, hold=BAR)


@pytest.mark.parametrize("r, base, word", [(noisy(1.0), 0.0, "Ahead of its base"), (noisy(1.0), 500.0, "no difference shown"),
                                           (noisy(0.01), 500.0, "Behind its base"), (noisy(0.01), -500.0, "no difference shown")])
def test_h165_both_conditions(w, r, base, word):
    sixty(w, r, base)
    o = f.h165_book(w.src("2027-01-01"), "b_trend30", "b_targets")
    assert o.verdict == word


def test_h165_59_is_silent_and_later_trades_do_not_count(w):
    sixty(w, noisy(1.0), 0.0, n=59)
    silent(f.h165_book(w.src("2027-01-01"), "b_trend30", "b_targets"))
    t = ms("2026-12-25")
    w.trade("b_trend30", "BTCUSDT", t, hold=BAR)
    a = f.h165_book(w.src("2027-01-01"), "b_trend30", "b_targets")
    w.many("b_trend30", "ETHUSDT", 9, t + DAY, r=-500.0, hold=BAR)
    assert f.h165_book(w.src("2027-02-01"), "b_trend30", "b_targets").lines[0] == a.lines[0] and a.num["n"] == 60


@pytest.mark.parametrize("pct, word", [(lambda k: 1.0 + 0.5 * (-1) ** k, "ahead"), (lambda k: -1.0 + 0.5 * (-1) ** k, "behind"),
                                       (lambda k: 0.5 * (-1) ** k, "undecided")])
def test_h165_s1_is_the_engines_own_record_at_30_closed(w, pct, word):
    from engine15 import signals
    ev = [{"ev": "start", "k": "start", "t": "2026-11-17T04:58:03Z"}]
    for k in range(32):
        rule = "trail" if k == 3 else None                           # a trail signal is never pooled
        for e, t, more in (("signal", 0, {"rule": rule, "side": 1}), ("filled", 1, {}), ("closed", 2, {"pct": pct(k), "r": pct(k)})):
            if not (e != "signal" and k == 5):                       # one that never filled
                ev.append(dict({"ev": e, "k": k, "id": "S%d" % k, "t": f.utc(ms("2026-11-18") + (k * 4 + t) * 3600000).replace(" ", "T") + ":00Z"}, **more))
    p = os.path.join(w.dir, "sig.jsonl")
    open(p, "w").write("".join(json.dumps(e) + "\n" for e in ev))
    o = f.h165_s1(w.src("2026-12-20", signals=p))
    sb = signals.scoreboard(ev)
    assert o.verdict == word and sb["follow"]["n"] == 30 and sb["verdict"].startswith(word)
    assert [round(o.num["lo"], 2), round(o.num["hi"], 2)] == sb["follow"]["range90_usd"]
    open(p, "w").write("".join(json.dumps(e) + "\n" for e in ev[:-1]))
    silent(f.h165_s1(w.src("2026-12-20", signals=p)))


# ------------------------------------------------------------------ H167, H168
@pytest.mark.parametrize("r, word", [(noisy(1.0), "ahead"), (noisy(-1.0), "behind"), (noisy(0.0), "undecided")])
def test_h167_per_pair(w, r, word):
    w.many("", "EURUSD", 30, ms("2026-12-11"), r=r, prefix="fx_trades_")
    w.many("", "NZDUSD", 29, ms("2026-12-11"), r=5.0, prefix="fx_trades_")
    outs = dict((o.title[:6], o) for o in f.h167(w.src("2027-02-01")))
    assert outs["EURUSD"].verdict == word
    silent(outs["NZDUSD"])
    outs = dict((o.title[:6], o) for o in f.h167(w.src("2027-06-10")))
    assert outs["NZDUSD"].verdict == "too few trades to judge (29 of 30)" and outs["USDCAD"].verdict == "no trades yet"


def calls(n_days, hit, persist):
    rng, T = np.random.default_rng(1), ("up", "down", "range")
    rec = dict((p, []) for p in f.FX_PAIRS)
    for d in range(n_days):
        for p in f.FX_PAIRS:
            real = T[rng.integers(3)]
            wrong = T[(T.index(real) + 1) % 3]
            rec[p].append({"day": f.day_of(ms("2026-12-10") + d * DAY), "trend": real if rng.random() < hit else wrong, "score": 70 if d % 2 else 30,
                           "real": real, "persist": real if rng.random() < persist else wrong, "graded_day": f.day_of(ms("2027-01-04") + d * DAY)})
            rec[p][-1]["ok"] = rec[p][-1]["trend"] == real
    return rec


@pytest.mark.parametrize("hit, persist, word", [(0.9, 0.3, "passes forward, all three legs"), (0.9, 0.95, "does NOT pass forward"),
                                                (0.3, 0.1, "does NOT pass forward")])
def test_h168_the_three_legs(w, hit, persist, word):
    p = os.path.join(w.dir, "fx.json")
    json.dump({"regime": calls(60, hit, persist)}, open(p, "w"))
    silent(f.h168(w.src("2027-03-04", fx_state=p))[0])               # the 360th is graded by that day's own bar
    (o,) = f.h168(w.src("2027-03-05", fx_state=p))
    assert o.num["calls"] == 360 and o.verdict == word
    json.dump({"regime": calls(50, hit, persist)}, open(p, "w"))
    silent(f.h168(w.src("2027-06-09", fx_state=p))[0])
    assert f.h168(w.src("2027-06-10", fx_state=p))[0].num["calls"] == 300


# ------------------------------------------------------------------ the command
def test_it_runs_through_stdin_and_writes_nothing(w):
    import subprocess
    w.src("2026-12-13")
    before = sorted(os.listdir(w.dir))
    r = subprocess.run([sys.executable, "-", "--only", "H154,H157", "--root", ROOT, "--live-dir", w.live, "--state", os.path.join(w.dir, "state.json"),
                        "--journal", w.jdir, "--now", "2026-12-13"], input=open(os.path.join(ROOT, "research", "forward_reads_h153.py"), encoding="utf-8").read(),
                       text=True, encoding="utf-8", capture_output=True, cwd=w.dir)
    assert r.returncode == 0 and "not due (closed trades 0 and 0 of 30" in r.stdout and "## H157" in r.stdout, r.stderr
    assert sorted(os.listdir(w.dir)) == before
