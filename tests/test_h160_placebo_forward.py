# -*- coding: utf-8 -*-
"""research/h160_placebo_forward.py on made-up bars: no draw before a study's date, the 98% gate, the registered words,
draws that can be resumed. The designs themselves are held by tests/test_queue_placebo.py.

    py -3 -m pytest -q -p no:cacheprovider tests/test_h160_placebo_forward.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "research"), os.path.join(ROOT, "research", "queue"), os.path.join(ROOT, "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import forward_reads_h153 as fr  # noqa: E402
import h160_placebo_forward as H  # noqa: E402
import placebo as P  # noqa: E402
from test_queue_placebo import _ctx  # noqa: E402
from test_shadows import random_inputs  # noqa: E402


@pytest.fixture(autouse=True)
def _studies_as_they_were(monkeypatch):
    monkeypatch.setattr(P, "STUDIES", dict((k, dict(v)) for k, v in P.STUDIES.items()))


def contexts(markets=("BTCUSDT", "ETHUSDT", "SPX"), n=1500):
    return dict((a, _ctx(random_inputs(n=n, seed=3 + i), a)) for i, a in enumerate(markets))


def live_of(ctx, study="H80"):
    """The live book's closed trades as the CSV would give them: the replay's own."""
    tr = P.run_book(ctx, H.shadows.CHALLENGERS[H.BOOK.get(study, "b_targets")]["rule"])["trades"]
    return [{"t_in": int(ctx["tms"][int(t.i_in)]), "side": int(t.side)} for t in tr.itertuples()]


def src(tmp_path, now):
    return fr.Src(ROOT, str(tmp_path / "live"), str(tmp_path / "state.json"), str(tmp_path / "journal"), fr.ms(now))


def test_seeds_and_draw_counts_are_the_registered_ones():
    assert [H.SEEDS[s] for s in ("H80", "H81b", "H82b", "H83", "H84", "H85", "H86")] == [
        2026120980, 2026120981, 2026120982, 2026120983, 2026120984, 2026120985, 2026120986]
    assert dict((s, P.STUDIES[s]["draws"]) for s in H.SEEDS) == {
        "H80": 10000, "H81b": 200000, "H82b": 200000, "H83": 10000, "H84": 11000, "H85": 13000, "H86": 10000}


@pytest.mark.parametrize("study, now", [("H81b", "2027-05-01"), ("H82b", "2027-05-01"), ("H84", "2027-05-21 23:59"),
                                        ("H86", "2027-05-21 23:59"), ("H80", "2027-11-21 23:59"),
                                        ("H83", "2027-11-21 23:59"), ("H85", "2027-11-21 23:59")])
def test_before_its_date_a_study_is_refused_and_nothing_is_loaded_or_written(tmp_path, monkeypatch, capsys, study, now):
    def never(*_a):
        raise AssertionError("a forward row was touched before the date")
    for f in ("inputs", "prepare", "draws"):
        monkeypatch.setattr(H, f, never)
    out = tmp_path / "out"
    assert H.run(src(tmp_path, now), study, str(out), 1.0) is None
    said = capsys.readouterr().out
    assert said.startswith("%s: not due (" % study) and "VERDICT" not in said and len(said.splitlines()) == 1
    assert not out.exists()


@pytest.mark.parametrize("up, low, word", [
    (0.0071, 0.99, "the real book IS distinguishable from its placebo forward at p = 0.0071"),
    (0.0072, 0.99, "a hint only, one of seven, at p = 0.0072"),
    (0.05, 0.96, "a hint only, one of seven, at p = 0.0500"),
    (0.0501, 0.95, "NOT distinguishable forward at p = 0.0501"),
    (0.97, 0.04, "NOT distinguishable forward at p = 0.9700; worse than its placebo (lower-tail p = 0.0400)")])
def test_the_registered_words(up, low, word):
    assert H.words(up, low) == word


def test_the_gate_needs_98_percent_of_the_live_trades_both_ways():
    ctx = contexts(("BTCUSDT",))["BTCUSDT"]
    live = live_of(ctx)
    n = len(live)
    assert n > 30
    assert H.gate(ctx, "H80", live) == (n, n, n)
    miss = int(0.02 * n)                                             # as many as 98% still allows
    moved = [dict(t, t_in=t["t_in"] + 1) if k < miss else t for k, t in enumerate(live)]
    assert H.gated("H80", {"BTCUSDT": ctx}, {"BTCUSDT": moved})[1] == {}
    moved = [dict(t, t_in=t["t_in"] + 1) if k <= miss else t for k, t in enumerate(live)]
    ok, left, rec = H.gated("H80", {"BTCUSDT": ctx}, {"BTCUSDT": moved})
    assert ok == {} and left == {"BTCUSDT": "%d of %d" % (n - miss - 1, n)} and not rec["BTCUSDT"]["ok"]
    assert H.gated("H80", {"BTCUSDT": ctx}, {"BTCUSDT": []})[1]      # no live trade to check against: left out, named


def due(monkeypatch, study, ctxs, live, n_draws):
    cut = fr.ms("2027-11-22")
    monkeypatch.setattr(fr, "h160_gate", lambda _s: {study: (cut, None)})
    monkeypatch.setattr(H, "inputs", lambda _s, _st, _c: (ctxs, live))
    P.STUDIES[study]["draws"] = n_draws


def test_btc_or_eth_below_the_gate_stops_the_study(tmp_path, monkeypatch, capsys):
    ctxs = contexts()
    live = dict((a, live_of(c)) for a, c in ctxs.items())
    live["ETHUSDT"] = live["ETHUSDT"][::2]
    due(monkeypatch, "H86", ctxs, live, 4)
    assert H.run(src(tmp_path, "2027-12-01"), "H86", str(tmp_path / "o"), 1.0) is None
    said = capsys.readouterr().out
    assert "cannot be run as registered (the gate failed on ETHUSDT)" in said and "VERDICT" not in said


@pytest.mark.parametrize("study", ["H81b", "H82b", "H84", "H86"])
def test_a_due_study_runs_leaves_a_failing_market_out_and_resumes_to_the_same_numbers(tmp_path, monkeypatch, capsys, study):
    monkeypatch.setattr(H, "BATCH", 3)

    def once(folder, minutes):
        ctxs = contexts()
        live = dict((a, live_of(c, study)) for a, c in ctxs.items())
        live["SPX"] = live["SPX"][::2]
        due(monkeypatch, study, ctxs, live, 6)
        return H.run(src(tmp_path, "2027-12-01"), study, str(tmp_path / folder), minutes)
    a = once("a", 5.0)
    said = capsys.readouterr().out
    assert "Left out: SPX" in said and "VERDICT: " + a["verdict"] in said
    assert a["draws_used"] == 6 and list(a["left_out"]) == ["SPX"] and a["seed"] == H.SEEDS[study]
    assert set(a["per_market"]) == {"BTCUSDT", "ETHUSDT"}
    folder = tmp_path / "a" / study
    parts = sorted(x for x in os.listdir(str(folder)) if x.endswith(".npz"))
    os.remove(str(folder / parts[-1]))                               # a kill before the last block
    b = once("a", 5.0)
    assert json.dumps(b["cells"]) == json.dumps(a["cells"]) and json.load(open(str(folder / "results.json")))["verdict"] == a["verdict"]
    c = once("b", -1.0)                                              # out of time: no number, no verdict
    assert c is None and not (tmp_path / "b" / study / "results.json").exists()


def test_draws_of_another_window_are_refused(tmp_path, monkeypatch):
    ctxs = contexts(("BTCUSDT", "ETHUSDT"))
    live = dict((a, live_of(c)) for a, c in ctxs.items())
    due(monkeypatch, "H81b", ctxs, live, 4)
    H.run(src(tmp_path, "2027-12-01"), "H81b", str(tmp_path / "o"), 5.0)
    monkeypatch.setattr(fr, "h160_gate", lambda _s: {"H81b": (fr.ms("2027-11-23"), None)})
    with pytest.raises(RuntimeError, match="another window"):
        H.run(src(tmp_path, "2027-12-01"), "H81b", str(tmp_path / "o"), 5.0)


def test_the_window_takes_the_journals_inputs_at_the_bars_open_and_ends_at_the_date(tmp_path):
    n, t0 = 300, fr.ms("2026-11-11")
    times = pd.date_range("2026-11-11", periods=n, freq="15min", tz="UTC")
    px = dict((k, np.full(n, 100.0)) for k in ("open", "high", "low", "close"))
    ev = pd.DataFrame({"atr15": 1.0, "atr1h": 2.0, "shock": True, "tide": 9.0, "htf_bias": 9.0, "release_soon": True}, index=times)
    folder = tmp_path / "journal"
    folder.mkdir()
    rec = {"asset": "BTCUSDT", "i": 1, "time": fr.utc(t0 + 101 * fr.BAR), "htf_bias": -1, "tide": -0.25, "release_soon": False,
           "odds": {"up": 0.2, "down": 0.5, "neither": 0.3}, "risk": {"high": False}}
    (folder / "2026-11-12.jsonl").write_text(json.dumps(rec) + "\n")
    J = H.journal_inputs(str(folder))["BTCUSDT"]
    assert list(J) == [t0 + 100 * fr.BAR]                            # the journal's time is the close of that bar
    c = H.context("BTCUSDT", ev, px, times, J, t0 + 96 * fr.BAR, t0 + 200 * fr.BAR)
    assert (c["lo"], c["n"]) == (96, 200) and len(c["tms"]) == 200 and c["tms"][-1] < t0 + 200 * fr.BAR
    L = H.labels
    assert [c["inp"]["odds"][100, k] for k in (L.UP, L.DOWN, L.NEITHER)] == [0.2, 0.5, 0.3]
    assert (c["inp"]["bias"][100], c["inp"]["tide"][100], c["inp"]["shock"][100], c["inp"]["guard"][100]) == (-1, -0.25, False, False)
    assert np.isnan(c["inp"]["odds"][101]).all() and c["inp"]["bias"][101] == 0   # no journal line: nothing from the refit
