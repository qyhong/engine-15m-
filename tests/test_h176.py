# -*- coding: utf-8 -*-
"""H176 (research/h176_cross_alarm.py) on made-up bars: the fast halving equals the engine's own resumed book, the odds are
backtest.prepare's, the random draws keep the registered counts, and neither the alarm nor the rule sees the future.

    py -3 -m pytest tests/test_h176.py -q
"""
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h171_rally_drill as h171  # noqa: E402
import h176_cross_alarm as h176  # noqa: E402
from engine15 import backtest, data, evidence, labels, shadows  # noqa: E402
from engine15.config import CFG, voting_for  # noqa: E402
from test_engine import make_bars  # noqa: E402

START = "2022-12-05"                                             # a Monday; 8,000 bars: to the end of February 2023


def make_book(m, folder, seed, n=8000):
    """One market's files as `prep` leaves them, from a random walk and slowly moving random odds."""
    df = make_bars(n=n, seed=seed, start=START)
    rng = np.random.RandomState(seed + 50)
    px = dict((k, df[k].values) for k in ("open", "high", "low", "close"))
    lead = pd.Series(rng.normal(0, 1, n)).ewm(span=150).mean().values
    up = 0.35 + 0.9 * lead / np.abs(lead).max() * 0.35
    o = np.empty((n, 3))
    o[:, labels.UP], o[:, labels.DOWN] = up, 0.7 - up
    o[:, 3 - labels.UP - labels.DOWN] = 0.3
    atr = pd.Series(px["high"] - px["low"]).rolling(14, min_periods=1).mean().values
    tgt = pd.DataFrame(dict((c, np.full(n, np.nan)) for c in shadows.TARGET_COLS))
    tgt["reach_24h_med_pct"] = 0.6
    name = h171.book_name("setups", m)
    spec, cfg = shadows.CHALLENGERS[name], shadows.asset_cfg(m, dict(CFG))
    inp = {"px": px, "odds": o, "shock": np.zeros(n, bool), "tide": np.zeros(n), "unit": 4 * atr, "bias": np.zeros(n), "guard": np.zeros(n, bool)}
    aux = {"atr15": atr, "sw_lo": pd.Series(px["low"]).rolling(9).min().values, "sw_hi": pd.Series(px["high"]).rolling(9).max().values, "targets": tgt}
    tms = np.asarray(data.to_ms(df.index), dtype=np.int64)
    lo = 200
    b = shadows.run(px, o, inp["shock"], inp["tide"], inp["unit"], cfg, lo, n, bias=inp["bias"], guard=inp["guard"], rule=spec["rule"], aux=aux,
                    times_ms=tms, row_of=lambda k: tgt.iloc[k])
    np.savez(os.path.join(folder, "book_%s.npz" % m), tms=tms, close=px["close"], eq_setups=b["equity"], lead=up)
    b["trades"].to_csv(os.path.join(folder, "trades_setups_%s.csv" % m), index=False)
    with open(os.path.join(folder, "inputs_%s.pkl" % m), "wb") as fh:
        pickle.dump({"inp": inp, "cfg": cfg, "rule": spec["rule"], "lo": lo, "hi": n, "times_ms": tms, "aux": aux}, fh)
    e = b["equity"]
    return {"first_idx": lo, "lo": lo, "books": {"setups": {"book": name, "rule": spec["rule"], "open_at_end": b["state"], "gain_pct": round((e[-1] / 10000 - 1) * 100, 2),
            "worst_fall_pct": -1.0, "trades": len(b["trades"]), "settings": {"early_fill": cfg["early_fill"]}}}}


@pytest.fixture(scope="module")
def books(tmp_path_factory):
    folder = str(tmp_path_factory.mktemp("h176"))
    mk = {}
    for i, m in enumerate(("BTCUSDT", "XAUUSD", "SPX")):           # early fills and the trail; one bar late; the plain case
        mk[m] = make_book(m, folder, 11 + i)
        with open(os.path.join(folder, "meta_%s.json" % [g for g in h171.GROUPS if m in h171.GROUPS[g]][0]), "w") as fh:
            json.dump({"markets": {m: mk[m]}}, fh, default=str)
    old, h176.WORK = h176.WORK, folder
    tms = np.load(os.path.join(folder, "book_SPX.npz"))["tms"]
    Bs = dict((m, h176.Book(m, tms)) for m in mk)
    yield Bs, tms
    h176.WORK = old


def test_halving_equals_the_engine(books):
    Bs, _ = books
    rng = np.random.RandomState(3)
    for m, B in Bs.items():
        assert len(B.tr) > 12, m
        acts, kinds = {}, set()
        for i in rng.permutation(np.flatnonzero(B.act >= 0)):
            acts.setdefault(int(B.tid[i]), int(B.act[i]))
        ev = sorted(acts.items(), key=lambda x: x[1])
        kinds = {B.tr[k]["why"] for k, _ in ev}
        assert len(kinds) >= 2, (m, kinds)                        # stopped, trailed, at target: not one kind only
        e, done = h176.engine_run(B, [j for _, j in ev], "halve")
        assert done == [j for _, j in ev]
        f = h176.equity_after(B, ev)
        assert np.nanmax(np.abs(e[B.lo:] / f[B.lo:] - 1)) < 1e-9, m
        assert abs(f[-1] / B.eq[-1] - 1) > 1e-6
        same = h176.equity_after(B, [])
        assert np.nanmax(np.abs(same[B.lo:] / B.eq[B.lo:] - 1)) < 1e-9


def test_a_resumed_engine_book_is_the_same_book_and_a_close_ends_the_short(books):
    for m, B in books[0].items():
        e, _ = h176.engine_run(B, [], "halve")
        assert np.array_equal(e, B.eq, equal_nan=True)
        i = int(np.flatnonzero((B.act >= 0) & (B.act < np.array([B.tr[k]["i1"] if k >= 0 else 0 for k in B.tid])))[5])
        e, done = h176.engine_run(B, [i], "close")
        assert done == [i] and np.array_equal(e[B.lo:i + 1], B.eq[B.lo:i + 1])
        j = int(B.act[i])
        q = B.tr[B.tid[i]]["q"] * (0.5 if B.tr[B.tid[i]]["t1"] < j else 1)
        want = B.eq[j - 1] - q * (B.o[j] - B.c[j - 1]) - B.fee * q * (B.tr[B.tid[i]]["p"] + B.o[j])
        assert abs(e[j] / want - 1) < 5e-3                         # flat at that open (a new trade may open on that bar's close)


def test_rule_and_draws(books, monkeypatch):
    Bs, tms = books
    al = [(int(tms[k]) + h176.BAR, ["BTCUSDT", "XAUUSD", "SPX"][i % 3]) for i, k in enumerate(range(400, 7800, 37))]
    acts = h176.rule_acts(Bs, al)
    assert len(acts) > 20 and len({(a["m"], a["k"]) for a in acts}) == len(acts)     # a trade at most once
    for a in acts:
        B = Bs[a["m"]]
        assert a["src"] != a["m"] and B.tms[a["j"]] >= a["t"]                         # another market, never before the alarm bar closed
        assert a["j"] == B.at(a["t"]) + 1 + B.delay
    weeks = np.arange(min(a["week"] for a in acts), (int(tms[-1]) - h176.WEEK0) // (7 * h176.DAY) + 1)
    cells = {}
    for w in weeks:
        cells.setdefault(h176.cell_of(w), []).append(int(w))
    cells = dict((c, np.array(x)) for c, x in cells.items())
    count = lambda x: pd.Series([(m, h176.cell_of((Bs[m].close_ms[j - 1 - Bs[m].delay] - 1 - h176.WEEK0) // (7 * h176.DAY))) for m, j in x]).value_counts().to_dict()   # noqa: E731
    want = pd.Series([(a["m"], h176.cell_of(a["week"])) for a in acts]).value_counts().to_dict()
    rng, seen = np.random.RandomState(1), set()
    for _ in range(20):
        d, lost = h176.draw(Bs, acts, cells, rng)
        assert len(d) + lost == len(acts) and len({(m, k) for m, k, _ in d}) == len(d)
        if not lost:
            assert count([(m, j) for m, _, j in d]) == want
        seen.add(tuple(sorted(d)))
    assert len(seen) == 20
    # the group: the arithmetic on the mean equals the mean of the books' own curves
    monkeypatch.setattr(h176, "T0", int(tms[0])), monkeypatch.setattr(h176, "MID", int(tms[4000])), monkeypatch.setattr(h176, "T1", int(tms[-1]) + h176.BAR)
    G = h176.Group(Bs, tms)
    s = G.steps([(a["m"], a["k"], a["j"]) for a in acts])
    per = []
    for m, B in Bs.items():
        f = h176.equity_after(B, [(a["k"], a["j"]) for a in acts if a["m"] == m])
        st = np.zeros(B.n)
        st[B.lo], st[B.lo + 1:] = f[B.lo] / 10000 - 1, f[B.lo + 1:] / f[B.lo:-1] - 1
        per.append(st)
    assert np.abs(s - np.mean(per, axis=0)).max() < 1e-12


def test_twins_left_out(books):
    Bs, tms = books
    al = [(int(tms[k]) + h176.BAR, "XAGUSD") for k in range(400, 7800, 97)]
    assert any(a["m"] == "XAUUSD" for a in h176.rule_acts(Bs, al))
    assert not any(a["m"] == "XAUUSD" for a in h176.rule_acts(Bs, al, twins=False))


def test_the_alarm_never_sees_the_future(books, monkeypatch):
    monkeypatch.setattr(h171, "MIN_PRIOR", 10 * h176.DAY)
    Bs, _ = books
    full, n = h176.alarms(Bs)
    assert sum(n.values()) >= 5

    class Cut:
        pass
    cut = {}
    for m, B in Bs.items():
        cut[m] = Cut()
        cut[m].tms, cut[m].c, cut[m].D = B.tms[:5000], B.c[:5000], B.D
    part, _ = h176.alarms(cut)
    end = int(Bs["SPX"].tms[4999]) + h176.BAR
    assert part == [x for x in full if x[0] <= end]


@pytest.fixture(scope="module")
def readings():
    bars = {"BTCUSDT": make_bars(n=30000, seed=4)}                 # long enough for the 200-day readings to be ready
    return bars, evidence.build(bars)


@pytest.mark.parametrize("centred", [False, True])
def test_odds_are_the_engines(tmp_path, readings, centred):
    bars, ev = readings
    day = str((bars["BTCUSDT"].index[-1] - pd.Timedelta(days=240)).date())
    cfg = dict(CFG, assets=("BTCUSDT",), birth=day, train_floor=day, voting=voting_for("crypto"))
    from engine15 import leanprep
    X, ready = evidence.matrix(ev["BTCUSDT"])
    df = bars["BTCUSDT"].loc[ev["BTCUSDT"].index]
    y, res = labels.triple_barrier(df["open"].values, df["high"].values, df["low"].values, (cfg["barrier_atr"] * ev["BTCUSDT"]["atr1h"]).values, cfg["horizon"])
    lo, n = int(df.index.searchsorted(pd.Timestamp(cfg["birth"], tz="UTC"))), len(df)
    cfg["centred_prior"] = centred
    odds, _ = h176.odds_of({"BTCUSDT": X}, {"BTCUSDT": ready}, {"BTCUSDT": y}, {"BTCUSDT": res}, cfg, lo, lo, n, str(tmp_path / "fits"))
    if centred:                                                    # leanprep.prepare_live's own lines, whole matrix at once
        from engine15 import model
        probs, _, _ = leanprep.walk_forward_cached({"BTCUSDT": X}, {"BTCUSDT": ready}, {"BTCUSDT": y}, cfg, lo, lo, n, str(tmp_path / "fits"))
        trust = leanprep.trust_tail(probs, {"BTCUSDT": y}, {"BTCUSDT": res}, cfg, lo, n) * np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES])
        trust = model.cap_shares(trust / trust.sum(axis=1, keepdims=True), cfg["trust_cap"])
        sp = np.stack([(np.abs(X[lo:n][:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n - lo, bool) for v in model.VOICE_NAMES], axis=1)
        w = trust * sp
        t = w.sum(axis=1, keepdims=True)
        want = model.mix(probs["BTCUSDT"].arr, model.cap_shares(np.where(t > 0, w / np.where(t > 0, t, 1.0), trust), cfg["trust_cap"]))
    else:
        want = backtest.prepare(cfg=cfg, bars=bars, funding={"BTCUSDT": None}, live={"BTCUSDT": None})["odds"]["BTCUSDT"][lo:]
    assert np.isfinite(want).all(axis=1).sum() > 2000
    assert np.array_equal(odds["BTCUSDT"][lo:], want, equal_nan=True)


def test_the_whole_run_on_made_up_markets(tmp_path, monkeypatch):
    """prep's files -> check, rule, draws, variants, report: every line of it runs, and a failed check stops it."""
    monkeypatch.setattr(h171, "MIN_PRIOR", 10 * h176.DAY)
    monkeypatch.setattr(h176, "WORK", str(tmp_path)), monkeypatch.setattr(h176, "OUT", str(tmp_path / "out"))
    groups = {}
    for g, ms_ in h171.GROUPS.items():
        groups[g] = {"markets": dict((m, make_book(m, str(tmp_path), 31 + h171.MARKETS.index(m))) for m in ms_)}
        with open(tmp_path / ("meta_%s.json" % g), "w") as fh:
            json.dump(groups[g], fh, default=str)
    T = h176.ms("2022-12-05")
    monkeypatch.setattr(h176, "T0", T), monkeypatch.setattr(h176, "WEEK0", T), monkeypatch.setattr(h176, "DRAWS", 40)
    monkeypatch.setattr(h176, "MID", h176.ms("2023-01-16")), monkeypatch.setattr(h176, "T1", h176.ms("2023-02-20"))
    old = {"groups": groups, "window": dict((m, ["", ""]) for m in h171.MARKETS), "counts": dict(("%s sudden_alarm rally" % m, -1) for m in h171.MARKETS),
           "joint": {"setups": {"index": {"change_pct": 0.0, "worst_fall_pct": 0.0, "worst_30d": [{"from": "2023-01-02 00:00", "to": "2023-02-01 00:00", "chg": -1.0}]}}}}
    monkeypatch.setattr(h176, "h171_results", lambda: old)
    monkeypatch.setattr(sys, "argv", ["h176", "run"])
    with pytest.raises(SystemExit):
        h176.cmd_run()
    assert (tmp_path / "check.json").exists() and not (tmp_path / "out" / "results.json").exists()
    monkeypatch.setattr(sys, "argv", ["h176", "run", "--go-on"])
    h176.cmd_run()
    r = json.load(open(tmp_path / "out" / "results.json"))
    assert r["primary"]["halvings"] > 0 and r["A_twins_left_out"]["halvings"] <= r["primary"]["halvings"]
    assert r["primary"]["engine_check_max_gap"] < 1e-6
    text = open(tmp_path / "out" / "report.md", encoding="utf-8").read()
    assert "The pass conditions" in text and "twins left out" in text and "nan" not in text


def test_live_only_readings_are_empty_as_in_h171():
    from engine15 import evcache
    k = len(evidence.FEATURES)
    base = np.arange(1.0, k * 6 + 1).reshape(k, 6)
    X = evcache.FeatureRows([(False, base, i) for i in range(k)], 0, 6)
    got, want = np.asarray(h176.without_live(X[:5])), np.asarray(X[:5]).copy()
    cols = [evidence.FEATURES.index(f) for f in h176.LIVE_ONLY]     # every one is a feature
    want[:, cols] = 0.0
    assert np.array_equal(got, want) and not set(h176.LIVE_ONLY) & set(evidence.REQUIRED)
    made = {c for c in evidence.FEATURES if c in evidence.LIVE_RAW or c + "_raw" in evidence.LIVE_RAW}
    assert made == set(h176.LIVE_ONLY)
