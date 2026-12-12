# -*- coding: utf-8 -*-
"""H167 / H168: the six FX majors' paper books and regime card (engine15/fx_majors.py, fx_regime.py). No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_fx_majors.py

What is held here: the six pairs are in no market group and nothing published by the live step can name them; the
in-process patches are put back; a reading's window is 800 to 890 days; the thinking carried bar by bar gives the
odds the engine's own one-piece functions give (so nothing reads the future), however the steps are cut and through
a save and a load; the books start flat at the last bar of the first step, resume exactly, and survive the state
file's round trip; a step without a new bar changes nothing; the regime label uses closed daily bars only and equals
the engine's own reading; a call is written once and graded only when its 20 daily bars have closed; the file has
the agreed fields.
"""
import fnmatch
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import backtest, data, evidence, extdata, fx_majors as fx, fx_regime as rg, labels, live, model  # noqa: E402
from engine15.config import CFG  # noqa: E402
from test_engine import make_bars  # noqa: E402

PAIRS = fx.PAIRS
F, V = len(evidence.FEATURES), len(model.VOICE_NAMES)


# ------------------------------------------------------------------ outside the market groups
def test_version_and_switch():
    assert CFG["version"] == "think15-v5.2.23"
    assert CFG["fx_majors"]["page_key"] is False                    # the page.json key is OFF
    assert CFG["fx_majors"]["rules_of"] == "USDJPY" and len(PAIRS) == 6


def test_the_six_pairs_are_in_no_market_group_and_no_published_surface():
    grouped = [a for _g, assets in CFG["universes"] for a in assets]
    assert not set(PAIRS) & set(grouped) and not set(PAIRS) & set(CFG["assets"])
    assert not set(PAIRS) & set(extdata.MARKETS)                    # extdata knows them only inside fx.patched()
    for key in ("asset_cost", "max_leverage", "fill_delay", "be_t1", "half_t1", "t2_exit", "early_entry",
                "trail_stop", "size_by_stop", "monthly_support"):
        assert not set(PAIRS) & set(CFG.get(key) or ())             # no per-market setting names them
    from engine15 import setups, signals, setups_voice, vault_feed, members_view, shadows
    for mod in (setups, signals, setups_voice, vault_feed, members_view, shadows, live):
        src = open(mod.__file__, encoding="utf-8").read()
        assert "fx_majors" not in src and "fx_main" not in src
        for p in PAIRS:
            assert p not in src, "%s is named in %s" % (p, mod.__name__)
    assert fx.GROUP not in dict(CFG["universes"]) and fx.NAME not in shadows.MINDS
    for p in PAIRS:                                                 # the scoreboard and the allocator read these globs
        name = fx.TRADES_NAME % p
        assert not fnmatch.fnmatch(name, "trades_*.csv") and not fnmatch.fnmatch(name, "shadow_trades_*.csv")
    assert os.path.basename(fx.STATE_PATH) == "fx_majors_state.json"


def test_the_new_setting_rebuilds_no_reading_cache():
    from engine15 import evcache
    assert "fx_majors" not in evcache.reading_cfg()                 # no reading file names the key: a deploy of this
    base, files = evcache._reading_files()                          # version leaves the live reading cache alone
    assert "fx_majors.py" not in files and "fx_regime.py" not in files


def test_page_has_no_fx_key_while_the_switch_is_off():
    from engine15 import export
    src = open(export.__file__, encoding="utf-8").read()
    assert src.count('page["fx_majors"] = json.load(fh)') == 1 and '.get("page_key")' in src


def test_patches_are_put_back(tmp_path):
    before_path, before_load, before_duka = data.path_for, data.load, extdata.DUKA_DIR
    with fx.patched(str(tmp_path), store="X:/nowhere"):
        assert set(PAIRS) <= set(extdata.MARKETS) and extdata.MARKETS["USDCAD"]["yahoo"] == "CAD=X"
        assert data.path_for("EURUSD") == os.path.join(str(tmp_path), "eurusd_15m.csv")
        assert data.path_for("USDJPY") == before_path("USDJPY")     # every other market: as before
        assert extdata.open_mask("EURUSD", pd.DatetimeIndex(["2026-12-12 12:00"], tz="UTC"))[0] == False  # noqa: E712
        df = make_bars(n=10)
        with fx.window({"EURUSD": df}):
            assert data.load("EURUSD").equals(df) and data.load("EURUSD") is not df
        assert data.load is before_load
    assert data.path_for is before_path and extdata.DUKA_DIR == before_duka
    assert not set(PAIRS) & set(extdata.MARKETS)


def test_a_reading_sees_800_to_890_days():
    day = fx.DAY_MS
    for d in (0, 300, 799):                                         # before the first window is full: from the first bar
        assert fx.anchor_ms(fx.FIRST_MS + d * day) == fx.FIRST_MS
    for d in range(800, 3000, 7):
        t = fx.FIRST_MS + d * day + 12345
        a = fx.anchor_ms(t)
        assert 800 * day <= t - a < 890 * day and (a - fx.FIRST_MS) % (90 * day) == 0
    cms = fx.FIRST_MS + (np.arange(880, 900) * day)                 # a run of rows across one change of window start
    groups = fx.anchor_groups(cms, np.arange(20))
    assert [len(g) for g in groups] == [10, 10]


# ------------------------------------------------------------------ the thinking, carried bar by bar
def _planted(n=1300, seed=3):
    """Six pairs on one clock: random bars, planted readings (X, ready, a small evidence frame)."""
    rng = np.random.RandomState(seed)
    times = pd.date_range("2024-01-01", periods=n, freq="15min", tz="UTC")
    bars, X, ready, ev = {}, {}, {}, {}
    for p in PAIRS:
        c = 1.2 * np.exp(np.cumsum(rng.normal(0, 0.0008, n)))
        o = np.concatenate([[1.2], c[:-1]])
        sp = np.abs(rng.normal(0, 0.0004, n)) * c
        bars[p] = pd.DataFrame({"open": o, "high": np.maximum(o, c) + sp, "low": np.minimum(o, c) - sp, "close": c,
                                "volume": 0.0, "taker_buy": np.nan}, index=times)
        X[p] = rng.normal(0, 1, (n, F)) * (rng.rand(n, F) < 0.6)
        ready[p] = np.ones(n, bool)
        ready[p][:7] = False
        ready[p][rng.rand(n) < 0.02] = False
        ev[p] = pd.DataFrame({"atr1h": c * 0.002, "shock": rng.rand(n) < 0.05, "tide": rng.uniform(-1, 1, n),
                              "htf_bias": rng.choice([-1.0, 0.0, 1.0], size=n, p=[0.2, 0.6, 0.2]),
                              "release_soon": rng.rand(n) < 0.03, "reach_24h_med_pct": rng.uniform(0.2, 0.8, n)},
                             index=times)
    return times, bars, X, ready, ev


def _cfg(times):
    day = str(times[0].date())
    return dict(fx.group_cfg(), horizon=24, refit_every=64, train_step=16, min_train_rows=60, train_floor=day,
                birth=day, trust_halflife=80)


def _reference(times, bars, X, ready, ev, cfg, s0):
    """The engine's own one-piece computation: model.walk_forward from session s0, model.trust_path, and
    backtest.prepare's mixing. -> odds {pair: (n, 3)}"""
    n = len(times)
    y, res = {}, {}
    for p in PAIRS:
        b = bars[p]
        y[p], res[p] = labels.triple_barrier(b["open"].values, b["high"].values, b["low"].values,
                                             cfg["barrier_atr"] * ev[p]["atr1h"].values, cfg["horizon"])
    probs, models = model.walk_forward(X, ready, y, cfg, s0, floor_idx=0)
    assert len(models) >= 5
    trust = model.trust_path(probs, y, res, cfg)
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES])
    trust = trust * votes
    trust = model.cap_shares(trust / trust.sum(axis=1, keepdims=True), cfg.get("trust_cap"))
    odds = {}
    for p in PAIRS:
        speaks = np.stack([(np.abs(X[p][:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n, bool)
                           for v in model.VOICE_NAMES], axis=1)
        w = trust * speaks
        tot = w.sum(axis=1, keepdims=True)
        w = model.cap_shares(np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust), cfg.get("trust_cap"))
        odds[p] = model.mix(probs[p], w)
    return odds


def _seeded(tmp_path, times, X, ready, ev, cfg, s0):
    """A brain as fx.seed leaves it before it thinks: the training rows before s0 on disk, nothing fitted."""
    cms = data.to_ms(times)
    brain = fx.new_brain(times, cfg, str(tmp_path))
    for r in range(0, s0, cfg["train_step"]):
        brain.pending.append((int(cms[r]), dict((p, (X[p][r], bool(ready[p][r]), float(ev[p]["atr1h"].values[r])))
                                                for p in PAIRS)))
    brain.save()
    brain.n_done, brain.last_ms = s0, int(cms[s0 - 1])
    brain.save()
    return brain


@pytest.fixture()
def planted(monkeypatch):
    times, bars, X, ready, ev = _planted()

    def readings(bars_, common, rows):                              # the planted readings instead of evidence.build
        rows = np.asarray(rows)
        return dict((p, (ev[p].iloc[rows], X[p][rows], ready[p][rows])) for p in PAIRS)
    monkeypatch.setattr(fx, "readings", readings)
    return times, bars, X, ready, ev


def test_thinking_in_steps_equals_the_engines_one_piece_and_reads_no_future(planted, tmp_path):
    times, bars, X, ready, ev = planted
    cfg, n, s0 = _cfg(times), len(times), 640
    ref = _reference(times, bars, X, ready, ev, cfg, s0)
    assert np.isfinite(ref[PAIRS[0]][s0 + 5:]).any()
    _seeded(tmp_path, times, X, ready, ev, cfg, s0)
    got = dict((p, []) for p in PAIRS)
    for hi in (s0 + 1, s0 + 2, s0 + 3, s0 + 60, s0 + 61, s0 + 200, n - 1, n):   # single bars, catch-ups, across refits
        brain = fx.Brain(str(tmp_path)).load()                      # every step starts from the files alone
        part = dict((p, df.iloc[:hi]) for p, df in bars.items())    # the future is not there
        lo, odds, evn, _tm = fx.think(brain, part, times[:hi], hi, cfg)
        assert lo + len(odds[PAIRS[0]]) == hi and len(evn[PAIRS[0]]) == hi - lo + 1
        brain.save()
        for p in PAIRS:
            got[p].append(odds[p])
    brain = fx.Brain(str(tmp_path)).load()
    assert brain.n_done == n and brain.fits == len(range(s0, n, cfg["refit_every"]))
    assert len(brain.lat_ms) == len(range(0, n, cfg["train_step"])) and len(brain.tail_ms) == fx.TAIL
    for p in PAIRS:
        mine = np.concatenate(got[p])
        assert mine.shape == (n - s0, 3)
        assert np.allclose(mine, ref[p][s0:], rtol=0, atol=1e-10, equal_nan=True), p
        assert os.path.getsize(brain._xfile(p)) == len(brain.lat_ms) * F * 8
    lo, odds, evn, _tm = fx.think(brain, bars, times, n, cfg)       # no new session: nothing to think, nothing changes
    assert lo == n and len(odds[PAIRS[0]]) == 0 and evn is None and brain.n_done == n


def test_a_changed_timeline_or_other_constants_are_refused(planted, tmp_path):
    times, bars, X, ready, ev = planted
    cfg, s0 = _cfg(times), 640
    brain = _seeded(tmp_path, times, X, ready, ev, cfg, s0)
    moved = times[:5].append(times[6:])                             # a stored session vanished from the index
    with pytest.raises(RuntimeError):
        fx.think(brain, dict((p, df.loc[moved]) for p, df in bars.items()), moved, len(moved), cfg)
    assert fx.signature(cfg) != fx.signature(dict(cfg, l2=cfg["l2"] + 1))
    assert fx.signature(cfg) == fx.signature(dict(cfg))


# ------------------------------------------------------------------ the books
def test_books_start_flat_at_the_first_step_resume_and_survive_the_state_file(planted, tmp_path):
    times, bars, X, ready, ev = planted
    cfg, n, s0 = _cfg(times), len(times), 640
    ref = _reference(times, bars, X, ready, ev, cfg, s0)
    _seeded(tmp_path, times, X, ready, ev, cfg, s0)
    spath, out = str(tmp_path / "state.json"), str(tmp_path / "live")
    first_hi = s0 + 40                                              # the first step comes 40 sessions after the seed
    for hi in (first_hi, first_hi + 1, first_hi + 2, first_hi + 150, n - 3, n):
        brain = fx.Brain(str(tmp_path)).load()
        part = dict((p, df.iloc[:hi]) for p, df in bars.items())
        sst = fx.load_state(spath)
        first = not ((sst.get("books") or {}).get(fx.NAME))
        assert first == (hi == first_hi)
        lo, odds, evn, _tm = fx.think(brain, part, times[:hi], hi, cfg)
        prep, lead = fx.local_prep(part, times[:hi], lo, hi, odds, evn, cfg)
        assert lead == 1 and len(prep["times"]) == hi - lo + 1
        closed = fx.advance_books(sst, prep, lead, first, cfg)
        fx.journal_trades(closed, out)
        fx.save_state(sst, spath)
        brain.save()
        if first:                                                   # flat at the last bar of the first step
            for p in PAIRS:
                st = sst["books"][fx.NAME][p]
                assert st["pos"] == 0 and st["eq"] == fx.START_EQUITY and st["twin"]["sessions"] == 1
    sst = fx.load_state(spath)
    acfg = live.asset_cfg("USDJPY", cfg)
    assert acfg["be_t1"] and acfg["half_t1"] and acfg["t2_exit"] and acfg["cost_side"] == 0.0001
    assert BOOKS_CFG_HAS_NO_CAP(acfg)
    traded = 0
    for p in PAIRS:                                                 # one run_book call over the same sessions
        e, px = ev[p], dict((k, bars[p][k].values) for k in ("open", "high", "low", "close"))
        t1 = lambda i, side, entry, stop, e=e: live.plan_targets(int(side), float(entry), float(stop), e.iloc[max(i - 1, 0)]).get("target_1")  # noqa: E731
        t2 = lambda i, side, entry, stop, e=e: live.plan_targets(int(side), float(entry), float(stop), e.iloc[max(i - 1, 0)]).get("target_2")  # noqa: E731
        b = backtest.run_book(px, ref[p], e["shock"].values, e["tide"].values, (cfg["barrier_atr"] * e["atr1h"]).values,
                              acfg, first_hi - 1, n, bias=e["htf_bias"].values, guard=e["release_soon"].values,
                              t1_of=t1, t2_of=t2)
        st = sst["books"][fx.NAME][p]
        for k in ("pos", "idle", "qty", "entry", "stop", "eq", "why_in", "pending", "fees"):
            a, c = st[k], b["state"][k]
            assert a == pytest.approx(c, rel=1e-9, abs=1e-9) if isinstance(c, float) else a == c, (p, k)
        want = b["trades"][b["trades"].why_out != "OPEN"]
        path = os.path.join(out, fx.TRADES_NAME % p)
        have = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=["pnl_usd"])
        assert len(have) == len(want) and float(have.pnl_usd.sum()) == pytest.approx(float(want.pnl_usd.sum()), abs=1e-6)
        traded += len(want)
        if len(have):
            from engine15 import shadows
            assert list(have.columns) == [c for c in shadows.TRADE_COLS if c not in ("i_in", "i_out")] + ["time_in", "time_out"]
            part_open = int(bool(st["pos"] and st.get("t1_hit")))   # half out at Target 1, the rest still open:
            assert fx.trade_stats(p, out)["trades"] == st["stats"]["n"] + part_open <= len(have)   # the file has its row
        view = fx.book_view(st, fx.trade_stats(p, out))
        assert view["trades"] == st["stats"]["n"] and view["value"] == round(st["equity_marked"], 2)
        assert (view["open"] is None) == (st["pos"] == 0)
    assert traded > 20                                              # the books really traded


def BOOKS_CFG_HAS_NO_CAP(acfg):
    return "risk_budget_usd" not in acfg


def test_a_book_that_did_not_reach_the_last_bar_stops_the_step(planted, tmp_path, monkeypatch):
    times, bars, X, ready, ev = planted
    cfg, s0 = _cfg(times), 640
    brain = _seeded(tmp_path, times, X, ready, ev, cfg, s0)
    lo, odds, evn, _tm = fx.think(brain, bars, times[:s0 + 5], s0 + 5, cfg)
    prep, lead = fx.local_prep(bars, times[:s0 + 5], lo, s0 + 5, odds, evn, cfg)

    def boom(self, prep, a, cfg, start, n, old, books, log=None):
        raise ValueError("planted")
    monkeypatch.setattr(fx.FxBook, "book_call", boom)
    with pytest.raises(RuntimeError):
        fx.advance_books({"books": {}}, prep, lead, True, cfg)


# ------------------------------------------------------------------ the regime card
def test_score_and_trend_follow_the_registered_rule():
    assert [rg.trend_of(r) for r in ("TREND_UP", "MOMENTUM_UP", "TREND_DOWN", "MOMENTUM_DOWN", "RANGE", "TRANSITION",
                                     None)] == ["up", "up", "down", "down", "range", "range", None]
    assert rg.score_of("TREND_UP", 0.35) == 50 and rg.score_of("TREND_DOWN", 0.70) == 100 and rg.score_of("TREND_UP", 0.9) == 100
    assert rg.score_of("TREND_UP", 0.525) == 75 and rg.score_of("MOMENTUM_DOWN", 0.1) == 100
    assert rg.score_of("RANGE", 0.20) == 50 and rg.score_of("RANGE", 0.0) == 100 and rg.score_of("RANGE", 0.10) == 75
    assert rg.score_of("TRANSITION", 0.20) == 50 and rg.score_of("TRANSITION", 0.35) == 0 and rg.score_of("TRANSITION", 0.5) == 0
    assert rg.score_of("TRANSITION", 0.275) == 25 and rg.score_of("RANGE", float("nan")) == 0 and rg.score_of(None, 0.3) == 0
    assert rg.realised(100, 110, 20) == "up" and rg.realised(100, 90, 20) == "down"
    assert rg.realised(100, 103, 20) == "range" and rg.realised(100, 100, 0) == "range"
    assert rg.realised(100, 107, 20) == "up" and rg.realised(100, 106.9, 20) == "range"      # the 0.35 threshold


def test_regime_reading_is_the_engines_own_and_uses_closed_daily_bars_only():
    df = make_bars(n=30000, seed=4, start="2025-01-01")             # 312 days: the label needs 210 daily closes
    tab = rg.daily_table(df)
    assert str(tab.index[-1])[:10] == "2025-11-08"                  # the day still trading (9 Nov, half over) is absent
    assert tab["trend"].notna().sum() > 80 and set(tab["vol"].dropna()) == {"high", "low"}
    ev = evidence.build_one(df)                                     # the engine's readings on the same bars
    last_of_day = ev.groupby(ev.index.floor("D")).tail(1)
    last_of_day = last_of_day[last_of_day.index.floor("D").isin(tab.index)]
    assert list(last_of_day["regime"].values) == list(tab["regime"].values)
    assert np.allclose(last_of_day["vol_rank"].values.astype(float), tab["vol_rank"].values.astype(float), equal_nan=True)
    assert np.allclose(last_of_day["rg_er"].values.astype(float), tab["er"].values.astype(float), equal_nan=True)
    for cut in (22000, 26011, 29990):                               # cut the future off: no row already there changes
        part = rg.daily_table(df.iloc[:cut])
        assert len(part) < len(tab) or cut == 29990
        full = tab.loc[part.index]
        assert list(part["regime"]) == list(full["regime"]) and list(part["score"]) == list(full["score"])
        assert list(part["vol"]) == list(full["vol"]) and np.allclose(part["close"], full["close"])
    mid_day = rg.daily_table(df.iloc[:96 * 250 + 40])               # 40 bars into day 251: only 250 days are closed
    assert len(mid_day) == 250
    assert len(rg.daily_table(df.iloc[:96 * 250])) == 250           # the day's last bar has closed: it counts


def _table(closes, start="2026-01-01", regime="RANGE", vol_rank=0.7):
    idx = pd.date_range(start, periods=len(closes), freq="D", tz="UTC")
    t = pd.DataFrame({"close": np.asarray(closes, dtype=float), "regime": regime, "er": 0.1, "vol_rank": vol_rank}, index=idx)
    t["trend"] = [rg.trend_of(r) for r in t["regime"]]
    t["vol"] = ["high" if v >= 0.5 else "low" for v in t["vol_rank"]]
    t["score"] = [rg.score_of(r, e) for r, e in zip(t["regime"], t["er"])]
    return t


def test_a_call_is_written_once_and_graded_only_when_its_20_bars_have_closed():
    closes = np.concatenate([100 + np.sin(np.arange(30)), 100 + np.arange(1, 31) * 1.0])   # a range, then a straight rise
    tab = _table(closes)
    rec = []
    assert rg.new_calls(tab.iloc[:25], rec, "2026-01-11") == 15     # days 11 .. 25 January; nothing before the start
    assert rec[0]["day"] == "2026-01-11" and all(r["ok"] is None for r in rec)
    assert rg.grade_calls(tab.iloc[:25], rec) == 0                  # no call has 20 later bars yet
    assert rg.grade_calls(tab.iloc[:30], rec) == 0                  # the first call (bar 11) needs bar 31
    assert rg.tally(rec)["calls_scored"] == 0 and rg.tally(rec)["call_correct_pct"] is None
    assert rg.grade_calls(tab.iloc[:31], rec) == 1                  # bar 31 has closed: exactly one grade
    first = dict(rec[0])
    assert first["ok"] is not None and first["graded_day"] == "2026-01-31" and rec[1]["ok"] is None
    changed = tab.copy()
    changed["regime"], changed["trend"], changed["score"] = "TREND_UP", "up", 90   # a later reading says otherwise
    assert rg.new_calls(changed, rec, "2026-01-11") == 35           # only days not written yet are added
    assert rec[0] == first and rec[1]["trend"] == "range"           # a written call is never rewritten
    rg.grade_calls(changed, rec)
    assert rec[0] == first                                          # nor is its grade
    graded = [r for r in rec if r["ok"] is not None]
    assert len(graded) == 60 - 20 - 10 and all(r["day"] <= "2026-02-09" for r in graded)
    r40 = [r for r in rec if r["day"] == "2026-02-09"][0]           # bar 40: called "up", then 20 rising bars
    assert r40["trend"] == "up" and r40["real"] == "up" and r40["ok"] is True
    t = rg.tally(rec)
    assert t["calls_scored"] == 30 and t["calls_waiting"] == 20 and 0 <= t["call_correct_pct"] <= 100
    assert t["base_rate_pct"] >= 100.0 / 3 and t["persistence_n"] == 20       # days 11 .. 20 have no 20 bars behind them
    g = rg.grade_table(tab)
    assert g["real"].iloc[-20:].isna().all() and g["real"].iloc[:-20].notna().all()   # the last 20 bars: not graded
    part = rg.grade_table(tab.iloc[:45])
    assert list(part["real"].iloc[:25]) == list(g["real"].iloc[:25])   # a grade does not change when bars are added
    assert rg.since_of(tab) == "2026-01-01" and rg.since_of(changed.iloc[:0]) is None


# ------------------------------------------------------------------ the clock, the file
def test_main_step_busy_rule():
    close = 1_800_000_000 // 900 * 900
    assert fx.main_step_busy(close + 300, None) is False            # no page: nothing to wait for
    assert fx.main_step_busy(close + 300, close - 700) is True      # the page is older than the last close: stepping
    assert fx.main_step_busy(close + 300, close + 200) is False     # the page was written after it: done
    assert fx.main_step_busy(close + 850, close + 200) is True      # a minute before the next close
    assert fx.main_step_busy(close + 845, close - 9000) is True and fx.main_step_busy(close + 839, close - 9000) is True
    waits = []
    assert fx.wait_for_main(wait_s=0, sleep=waits.append, clock=lambda: close + 850) in (True, False)


def test_the_file_has_the_agreed_fields_and_a_web_copy(tmp_path, monkeypatch):
    bars = dict((p, make_bars(n=96 * 260, seed=i, start="2026-03-01")) for i, p in enumerate(PAIRS))
    sst = fx.load_state(str(tmp_path / "none.json"))
    sst["started_utc"], sst["regime_start_day"] = "2026-10-01T00:00:00Z", "2026-10-01"
    sst["books"] = {fx.NAME: {"EURUSD": {"pos": 1, "eq": 10050.0, "equity_marked": 10075.5, "entry": 1.1, "stop": 1.09,
                                          "qty": 9000.0, "t1": 1.12, "t2": 1.13, "t1_hit": False, "why_in": "ENTER",
                                          "opened_utc": "2026-11-01 10:15", "fees": 3.2,
                                          "stats": {"n": 4, "wins": 3}, "as_of_utc": "2026-11-15 23:45"}}}
    cards = fx.regime_cards(sst, bars)
    web = tmp_path / "web"
    web.mkdir()
    monkeypatch.setenv(fx.WEB_ENV, str(web))
    doc = fx.build_doc(sst, bars, cards, now=1.8e9, out_dir=str(tmp_path / "live"))
    path, web_path = fx.publish(doc, str(tmp_path / "live"))
    assert web_path == os.path.join(str(web), "fx_majors.json") and not [f for f in os.listdir(str(web)) if f.endswith(".tmp")]
    assert open(path, encoding="utf-8").read() == open(web_path, encoding="utf-8").read()
    d = json.load(open(path, encoding="utf-8"))
    assert d["schema"] == 1 and d["class"] == "FX" and d["generated_utc"].endswith("Z") and "NOT passed" in d["note"]
    assert [r["pair"] for r in d["fx_majors"]] == list(PAIRS)
    for r in d["fx_majors"]:
        assert r["group"] == "fx" and r["class"] == "FX" and r["as_of"].endswith("Z") and r["label"] == fx.LABEL
        assert r["regime"]["trend"] in ("up", "down", "range") and r["regime"]["vol"] in ("high", "low")
        assert 0 <= r["regime"]["score"] <= 100 and r["regime"]["since"] <= r["regime"]["day"]
        assert set(("value", "open", "trades")) <= set(r["book"]) and "call_correct_pct" in r
        assert r["calls_scored"] + r["calls_waiting"] == len(sst["regime"][r["pair"]]) > 20
        assert r["calls_scored"] == sum(1 for c in sst["regime"][r["pair"]] if c["ok"] is not None) > 0
    eur = d["fx_majors"][0]
    assert eur["book"]["value"] == 10075.5 and eur["book"]["trades"] == 4 and eur["book"]["wins"] == 3
    assert eur["book"]["open"] == {"side": "LONG", "entry": 1.1, "stop": 1.09, "target_1": 1.12, "target_2": 1.13,
                                   "target_1_hit": False, "quantity": 9000.0, "opened_by": "ENTER",
                                   "opened_utc": "2026-11-01 10:15"}
    assert eur["book"]["realized_usd"] == 50.0 and eur["book"]["unrealized_usd"] == 25.5
    assert d["fx_majors"][1]["book"]["open"] is None and d["fx_majors"][1]["book"]["value"] == 10000.0
    assert fx.page_block(str(tmp_path / "live")) == d
    for c in sst["regime"]["EURUSD"]:                               # forward calls only: none before the start day
        assert c["day"] >= "2026-10-01"
    json.dumps(sst)                                                 # the state is plain JSON


def test_fetch_asks_nothing_while_the_fx_week_is_shut(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(extdata, "update", lambda a, log=print: (asked.append(a), (None, 0))[1])
    fri = pd.date_range("2026-12-04 20:00", "2026-12-04 21:45", freq="15min", tz="UTC")   # Friday's last bars (winter)
    df = make_bars(n=len(fri))
    df.index = fri
    with fx.patched(str(tmp_path)):
        for p in PAIRS:
            data.save(p, df)
        sat = pd.Timestamp("2026-12-05 10:00", tz="UTC").timestamp()
        assert fx.fetch_bars(now=sat, log=lambda *_: None) == dict((p, 0) for p in PAIRS) and not asked
        mon = pd.Timestamp("2026-12-07 03:00", tz="UTC").timestamp()
        fx.fetch_bars(now=mon, log=lambda *_: None)
        assert asked == list(PAIRS)                                 # one request a pair once the week is open
