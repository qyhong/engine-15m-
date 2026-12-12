# -*- coding: utf-8 -*-
"""H154 / H155, the main-book twins (engine15/twin_main.py), on planted inputs. No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_twin_main.py

What is held here: each twin's settings are live.asset_cfg with at most its ONE key changed; t_main_live is
backtest.run_book called as live.py calls it; every book is flat before its first bar, resumes exactly however the
steps are cut, keeps stop / opened_utc / as_of_utc, and writes only its own keys; a throw inside one stops no other
book; the trade files carry the shadow books' columns; nothing published reads any of them.
"""
import inspect
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import backtest, live, monthly, shadows, twin_main as tw  # noqa: E402
from engine15.config import CFG  # noqa: E402
from test_regime_trust import fresh, planted  # noqa: E402

METALS, COINS = ["XAUUSD", "XAGUSD"], ["BTCUSDT", "ETHUSDT"]
GROUPS = (("metals", METALS), ("crypto", COINS))
BY = dict((b.NAME, b) for b in tw.BOOKS)
ON, NO_FT, NO_MS = BY["t_main_live"], BY["t_main_no_ft"], BY["t_main_no_ms"]
CORE = ("pos", "idle", "qty", "entry", "stop", "eq", "why_in", "pending", "fees")
SIX = ("BTCUSDT", "ETHUSDT", "XAUUSD", "XAGUSD", "WTI", "BRENT")


@pytest.fixture(autouse=True)
def _trail_as_in_v5_2_19(monkeypatch):
    """think15-v5.2.20 took the trail (and with it the fast trend) off the main books. These tests keep the twins'
    mechanics checked under the v5.2.19 rule, where every one of their differences acts; the shipped v5.2.20 case is
    test_shipped_v5_2_20_no_trail_so_no_ft_has_nothing_to_drop below."""
    monkeypatch.setitem(CFG, "trail_stop", SIX)
    monkeypatch.setitem(CFG, "trail_wait_signal", SIX)


def test_shipped_v5_2_20_no_trail_so_no_ft_has_nothing_to_drop(monkeypatch):
    assert CFG["version"] == "think15-v5.2.21"
    monkeypatch.setitem(CFG, "trail_stop", ())                            # the values in engine15/config.py
    monkeypatch.setitem(CFG, "trail_wait_signal", ())                     # (live.asset_cfg reads the global CFG)
    for a in METALS:
        c = live.asset_cfg(a, CFG)
        assert c["trail_stop"] is False and c["fast_trend"] is False      # H154's rule no longer acts live
    for a in COINS:
        assert live.asset_cfg(a, CFG)["monthly_support"] is True          # H155's still does


def four(n=700, birth=100):
    """A planted prep of the four markets: the two coins, and gold and silver on the same bars and odds (their own
    asset settings make them other books). The fast trend's three readings are planted so that it turns often."""
    prep = planted(n=n, birth=birth)
    for a in COINS:
        ev, c = prep["ev"][a], prep["px"][a]["close"]
        ema = pd.Series(c).rolling(24, min_periods=1).mean().values
        prep["ev"][a] = ev.assign(px=c, ma_4h_ema20_px=ema, ma_4h_ema20_slope=np.gradient(ema))
    for m, a in zip(METALS, COINS):
        for k in ("px", "ev", "odds"):
            prep[k][m] = prep[k][a]
    return prep


def band(asset, times, close):
    """A planted monthly band: on for three sessions in every five (monthly.near_support's shape)."""
    return (np.arange(len(close)) % 5) < 3


def walk(book, prep, sst, stops, lo=300, log=None):
    out = {}
    for stop in stops:
        for g, assets in GROUPS:
            for k, v in book.advance(prep, g, assets, lo, stop, sst, log=log).items():
                out[k] = v if k not in out else pd.concat([out[k], v], ignore_index=True)
    return out


def same(x, y, tol=1e-9):
    if isinstance(x, dict):
        return isinstance(y, dict) and set(x) == set(y) and all(same(x[k], y[k], tol) for k in x)
    if isinstance(x, (list, tuple)):
        return isinstance(y, (list, tuple)) and len(x) == len(y) and all(same(p, q, tol) for p, q in zip(x, y))
    if isinstance(x, float) and isinstance(y, (int, float)):
        return abs(x - y) <= tol * max(1.0, abs(x))
    return x == y


# ------------------------------------------------------------------ what each book is
def test_the_three_books_and_their_one_difference():
    assert tw.NAMES == ("t_main_live", "t_main_no_ft", "t_main_no_ms")
    assert ON.ASSETS == ("XAUUSD", "XAGUSD", "BTCUSDT", "ETHUSDT") and ON.DIFFERS == {}
    assert NO_FT.ASSETS == ("XAUUSD", "XAGUSD") and NO_FT.DIFFERS == {"fast_trend": False}
    assert NO_MS.ASSETS == ("BTCUSDT", "ETHUSDT") and NO_MS.DIFFERS == {"monthly_support": False}
    cfg = dict(CFG)
    for a in ON.ASSETS:
        assert ON.settings(a, cfg) == live.asset_cfg(a, cfg)                     # the live rule, nothing changed
    for book, key in ((NO_FT, "fast_trend"), (NO_MS, "monthly_support")):
        for a in book.ASSETS:
            mine, base = book.settings(a, cfg), live.asset_cfg(a, cfg)
            assert base[key] is True and mine[key] is False                      # the rule is live, and off in the twin
            assert set(mine) == set(base) and [k for k in base if mine[k] != base[k]] == [key]
    for a in METALS:                                                             # H154: the v5.2.14 rule keeps its 96
        assert NO_FT.settings(a, cfg)["trail_wait_max"] == 96 and NO_FT.settings(a, cfg)["trail_wait"] is True
    for a in COINS:                                                              # H155: size by the stop stays on
        assert NO_MS.settings(a, cfg)["size_by_stop"] is True
    for b in tw.BOOKS:
        assert "NOT passed" in b.TITLE and "paper only" in b.TITLE and b.LABEL == "NOT passed, paper only"


def test_the_live_call_this_module_copies_is_still_the_live_call():
    """book_call repeats live.step_group's run_book call. If that call changes, this fails: change book_call with it."""
    src = inspect.getsource(live.step_group)
    for piece in ('acfg = asset_cfg(a, cfg)', 'acfg["risk_budget_usd"] = risk_budget(a, state)',
                  'b = backtest.run_book(prep["px"][a], prep["odds"][a], ev["shock"].values, ev["tide"].values,',
                  '(cfg["barrier_atr"] * ev["atr1h"]).values, acfg, lo, n, state=old or None,',
                  'bias=ev["htf_bias"].values, guard=ev["release_soon"].values, t1_of=t1_of, t2_of=t2_of,',
                  'trail_aux = {"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]}',
                  'ftrend=backtest.fast_trend_of(ev, n) if acfg.get("fast_trend") else None,',
                  'msupport=_monthly_support(a, times, prep["px"][a]["close"], log) if acfg.get("monthly_support")'):
        assert piece in src, piece
    params = list(inspect.signature(backtest.run_book).parameters)
    assert params == ["px", "odds", "shock", "tide", "unit", "cfg", "lo", "hi", "cost_mult", "state", "bias", "guard",
                      "t1_of", "t2_of", "trail_aux", "ftrend", "msupport"]


def test_t_main_live_is_run_book_as_the_live_step_calls_it(monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = four()
    cfg, n, lo = dict(prep["cfg"]), 700, 300
    sst = fresh()
    got = walk(ON, prep, sst, (n,))
    for a in ON.ASSETS:
        ev, px = prep["ev"][a], prep["px"][a]
        acfg = live.asset_cfg(a, cfg)
        acfg["risk_budget_usd"] = live.risk_budget(a, {"books": {}})
        ax = shadows.aux_from_ev(ev, px)
        ref = backtest.run_book(px, prep["odds"][a], ev["shock"].values, ev["tide"].values,
                                (cfg["barrier_atr"] * ev["atr1h"]).values, acfg, lo, n, state=None,
                                bias=ev["htf_bias"].values, guard=ev["release_soon"].values, t1_of=None, t2_of=None,
                                trail_aux={"atr15": ax["atr15"], "sw_lo": ax["sw_lo"], "sw_hi": ax["sw_hi"]},
                                ftrend=backtest.fast_trend_of(ev, n) if acfg.get("fast_trend") else None,
                                msupport=band(a, prep["times"], px["close"]) if acfg.get("monthly_support") else None)
        st = sst["books"][ON.NAME][a]
        for k in CORE + ("trail_on", "wait_signal", "stop0"):
            assert same(st[k], ref["state"][k]), (a, k)
        closed = ref["trades"][ref["trades"].why_out != "OPEN"]
        mine = got[(ON.NAME, a)]
        assert len(mine) == len(closed) == st["stats"]["n"] > 3
        for k in ("side", "p_in", "p_out", "why_in", "why_out", "qty", "pnl_usd", "fees_usd", "equity", "i_out"):
            assert list(mine[k]) == list(closed[k]), (a, k)
        assert abs(st["eq"] - (10000.0 + mine.pnl_usd.sum())) < 1e-6
        assert abs(st["stats"]["pnl"] - mine.pnl_usd.sum()) < 1e-6
        assert abs(st["equity_marked"] - ref["equity"][n - 1]) < 1e-9


def test_a_twin_drops_its_one_array_and_nothing_else(monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = four()
    seen = []
    real = backtest.run_book

    def spy(*a, **k):
        seen.append(k)
        return real(*a, **k)
    monkeypatch.setattr(backtest, "run_book", spy)
    for book in tw.BOOKS:
        walk(book, prep, fresh(), (400,))
    calls = dict(zip([(b.NAME, a) for b in tw.BOOKS for g, assets in GROUPS for a in assets if a in b.ASSETS], seen))
    assert len(calls) == len(seen) == 8
    for (name, a), k in calls.items():
        metal = a in METALS
        assert (k["ftrend"] is not None) == (metal and name == ON.NAME), (name, a)
        assert (k["msupport"] is not None) == (not metal and name == ON.NAME), (name, a)
        assert k["trail_aux"] is not None and k["state"] is None and k["t1_of"] is None
    for a in ON.ASSETS:                                              # every other input is the very same object
        other = (NO_FT if a in METALS else NO_MS).NAME
        for key in ("bias", "guard"):
            assert np.array_equal(calls[(ON.NAME, a)][key], calls[(other, a)][key], equal_nan=True)


# ------------------------------------------------------------------ the forward books
@pytest.mark.parametrize("book", tw.BOOKS, ids=lambda b: b.NAME)
def test_flat_before_its_first_bar_and_the_same_however_the_steps_are_cut(book, monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = four()
    tms = shadows.data.to_ms(prep["times"])
    one, two = fresh(), fresh()
    assert book.NAME not in one["books"]
    c_one = walk(book, prep, one, (700,))
    c_two = walk(book, prep, two, (301, 302, 430, 431, 520, 521, 610, 700))
    assert set(one["books"]) == {book.NAME} and set(one["books"][book.NAME]) == set(book.ASSETS)
    assert set(one) <= {"version", "groups", "books", "late_starts", tw.MEM}    # only its own keys
    assert set(one["late_starts"]) == {book.NAME} and set(one[tw.MEM]) == {book.NAME}
    total = 0
    for a in book.ASSETS:
        x, y = one["books"][book.NAME][a], two["books"][book.NAME][a]
        assert same(x, y, 1e-7), a                                   # the whole record, the counts and days included
        ls = one["late_starts"][book.NAME][a]
        assert ls["ms"] == int(tms[300]) and ls["main_eq"] == 10000.0
        t1, t2 = c_one[(book.NAME, a)], c_two[(book.NAME, a)]
        assert list(t1.columns) == shadows.TRADE_COLS == list(t2.columns)
        assert len(t1) == len(t2) and t1.t_in_ms.min() >= tms[300]   # nothing before its first bar
        for k in ("t_in_ms", "t_out_ms", "side", "why_out"):
            assert list(t1[k]) == list(t2[k]), (a, k)
        for k in ("pnl_usd", "stop0", "risk_usd", "r_mult", "qty", "equity"):
            assert np.allclose(t1[k].astype(float), t2[k].astype(float), rtol=1e-9, atol=1e-9), (a, k)
        assert (t1.risk_usd > 0).all() and np.allclose(t1.r_mult, t1.pnl_usd / t1.risk_usd)
        assert np.allclose(np.abs(t1.p_in - t1.stop0) * t1.qty, t1.risk_usd)
        m = x[tw.META]
        assert m["sessions"] == 400 and 0 <= m["flat"] <= 400 and m["last_ms"] == int(tms[699])
        assert x["as_of_utc"] == str(prep["times"][699] + pd.Timedelta(minutes=15))[:16]
        assert "stop" in x and "opened_utc" in x
        if x["pos"]:
            assert x["stop"] is not None and x["opened_utc"] == shadows._utc(x["t_in_ms"]) and m["stop0"] is not None
            assert x["t_in_ms"] > t1.t_in_ms.max()
        else:
            assert x["stop"] is None and x["opened_utc"] is None and m["t_in_ms"] is None
        days = sorted(m["days"])
        assert days[0] == str(prep["times"][300])[:10] and days[-1] == str(prep["times"][699])[:10]
        assert m["days"][days[-1]][1] == round(x["equity_marked"], 2)
        v = shadows.asset_view(x)
        assert v["trades"] == len(t1) and v["status"] in ("LONG", "SHORT", "FLAT")
        assert book.view_extra(x) == {"label": tw.LABEL, "as_of_utc": x["as_of_utc"]}
        total += len(t1)
    assert total >= 8                                                # the fixture does trade
    for g, assets in GROUPS:
        if set(assets) <= set(book.ASSETS):
            f1, f2 = one[tw.MEM][book.NAME][g], two[tw.MEM][book.NAME][g]
            assert f1["sessions"] == f2["sessions"] == 400 and f1["gaps"] == f2["gaps"] == 0
            assert f1["worst_fall_pct"] < 0 and abs(f1["worst_fall_pct"] - f2["worst_fall_pct"]) < 1e-9
    again = walk(book, prep, one, (700,))                            # nothing new: nothing changes, nothing is closed
    assert again == {} and same(one["books"][book.NAME], two["books"][book.NAME], 1e-7)


def test_the_rules_act_in_the_on_book_and_never_in_its_twin(monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = four()
    sst = fresh()
    closed = {}
    for book in tw.BOOKS:
        closed.update(walk(book, prep, sst, (500, 700)))
    words = lambda name, a: sst["books"][name][a][tw.META]["reasons"]      # noqa: E731
    for a in METALS:
        assert any("fast_trend" in w for w in words(ON.NAME, a)) and not any("fast_trend" in w for w in words(NO_FT.NAME, a))
        assert not any("monthly" in w for w in words(ON.NAME, a))
    for a in COINS:
        assert sum(k for w, k in words(ON.NAME, a).items() if w.startswith("near_monthly_support")) > 0
        assert not any("monthly" in w for w in words(NO_MS.NAME, a)) and not any("fast_trend" in w for w in words(ON.NAME, a))
    for name, per in sst["books"].items():                           # each held-back decision is filed under its UTC day
        for st in per.values():
            m = st.get(tw.META)
            if m:
                assert dict((w, sum(v.values())) for w, v in m["reason_days"].items()) == m["reasons"]
                assert all(d in m["days"] for v in m["reason_days"].values() for d in v)
    differ = [a for a in ON.ASSETS
              if list(closed[(ON.NAME, a)].t_out_ms) != list(closed[((NO_FT if a in METALS else NO_MS).NAME, a)].t_out_ms)]
    assert differ                                                    # so the pair does come apart in this fixture


def test_the_cap_reads_the_twins_own_books(monkeypatch):
    seen = []
    monkeypatch.setattr(live, "risk_budget", lambda a, state: seen.append((a, state)) or None)
    prep = four()
    sst = fresh()
    sst["books"]["main"] = {"XAUUSD": {"pos": 1, "qty": 9e9, "entry": 1.0, "stop": 0.0, "eq": 1.0}}
    walk(ON, prep, sst, (400, 401))
    assert len(seen) == 8
    for a, state in seen[4:]:
        assert set(state) == {"books"} and set(state["books"]) == set(ON.ASSETS)     # never another book's records
        assert all(tw.META in st for st in state["books"].values())


def test_a_throw_in_one_market_or_one_book_stops_nothing(monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = four()
    good, said = fresh(), []
    for book in tw.BOOKS:
        walk(book, prep, good, (500,))
    real = backtest.run_book

    def bad(px, *a, **k):
        if px is prep["px"]["XAGUSD"] and a[4].get("fill_delay_bars") and k.get("ftrend") is None:   # t_main_no_ft's silver
            raise RuntimeError("planted")
        return real(px, *a, **k)
    monkeypatch.setattr(backtest, "run_book", bad)
    sst = fresh()
    for book in tw.BOOKS:
        walk(book, prep, sst, (500,), log=said.append)
    assert any("t_main_no_ft failed on XAGUSD" in s and "planted" in s for s in said)
    assert set(sst["books"][NO_FT.NAME]) == {"XAUUSD"}
    assert sst[tw.MEM][NO_FT.NAME]["metals"]["gaps"] == 1            # no guessed fall for a half-advanced pair
    for name in (ON.NAME, NO_MS.NAME):
        assert same(sst["books"][name], good["books"][name]), name
    assert same(sst["books"][NO_FT.NAME]["XAUUSD"], good["books"][NO_FT.NAME]["XAUUSD"])
    monkeypatch.setattr(backtest, "run_book", real)                  # the failed market is caught up at the next step
    for book in tw.BOOKS:
        walk(book, prep, sst, (520,), log=said.append)
    assert sst["books"][NO_FT.NAME]["XAGUSD"][tw.META]["sessions"] == 220


def test_they_run_last_in_the_shadow_step_and_a_failing_book_is_skipped(monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = planted(n=700, birth=100)
    src = open(shadows.__file__, encoding="utf-8").read()            # (other tests re-sort the registry: read the source)
    tail = src[src.index("from . import twin_main"):src.index("TARGET_COLS =")]
    assert src.count("from . import twin_main") == 1 and tail.count("MINDS[") == 1     # registered after every other book
    assert src.index("from . import twin_main") > src.rindex("from . import nocap_mind") > src.rindex("import old_lead_mind")
    for n_ in tw.NAMES:
        assert shadows.MINDS[n_]["module"] is BY[n_] and shadows.MINDS[n_]["label"] == tw.LABEL
    first, said = fresh(), []
    view, closed = shadows.advance(prep, "crypto", COINS, 640, first, start_lo=600, log=said.append)
    assert set(first["books"][ON.NAME]) == set(first["books"][NO_MS.NAME]) == set(COINS)
    assert NO_FT.NAME not in first["books"]                          # gold and silver's twin has no book on the coins
    assert any(ON.NAME in s and "paper" in s for s in said)
    assert view["books"][ON.NAME]["label"] == tw.LABEL and set(view["books"][ON.NAME]["assets"]) == set(COINS)
    row = [r for r in shadows.scoreboard({"crypto": view})["rows"] if r["book"] == NO_MS.NAME][0]
    assert row["assets"] == 2 and row["label"] == tw.LABEL
    monkeypatch.setattr(tw.TwinBook, "book_call", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(ON, "advance", lambda *a, **k: 1 / 0)
    sst, said2 = fresh(), []
    view2, _c = shadows.advance(prep, "crypto", COINS, 640, sst, start_lo=600, log=said2.append)
    assert ON.NAME not in sst["books"] and NO_MS.NAME not in sst["books"]
    assert any("shadow mind %s failed" % ON.NAME in s for s in said2)
    assert any("%s failed on BTCUSDT" % NO_MS.NAME in s for s in said2)
    assert ON.NAME not in view2["books"] and "b_targets" in view2["books"]
    for name in sst["books"]:                                        # every other book is exactly what it was
        assert sst["books"][name] == first["books"][name], name


def test_the_trade_files_are_the_shadow_books_files(tmp_path, monkeypatch):
    monkeypatch.setattr(monthly, "near_support", band)
    prep = four()
    closed = walk(ON, prep, fresh(), (700,))
    shadows.journal_trades(closed, out_dir=str(tmp_path))
    files = sorted(os.listdir(str(tmp_path)))
    assert files == ["shadow_trades_t_main_live_%s.csv" % a for a in sorted(ON.ASSETS)]
    for f in files:
        assert f[len("shadow_trades_"):].rsplit("_", 1)[0] == ON.NAME            # reports.scoreboard's book name
        df = pd.read_csv(str(tmp_path / f))
        assert list(df.columns) == [c for c in shadows.TRADE_COLS if c not in ("i_in", "i_out")] + ["time_in", "time_out"]
        assert df.time_in.notna().all() and df.pnl_usd.notna().all() and (df.time_out >= df.time_in).all()


def test_nothing_published_reads_them():
    from engine15 import setups, setups_voice, signals, vault_feed
    src = open(vault_feed.__file__, encoding="utf-8").read()
    for name in tw.NAMES:
        assert name in shadows.MINDS and name not in shadows.CHALLENGERS
        assert name not in (setups.BOOK, setups.TRAIL_BOOK, signals.BOOK) and name not in setups_voice.BOOKS.values()
        assert name not in src
    assert "twin_main" not in src and "t_main" not in src
    from shipped_values import SHIPPED
    assert set(SHIPPED["TRAIL_MARKETS"]) == {"BTCUSDT", "ETHUSDT"}  # markets, served by setups_voice.BOOKS only
    assert set(setups_voice.BOOKS.values()) == {"b_targets", "b_trail_setups"}
    for b in tw.BOOKS:                                               # another group's step, or a prep with no odds
        assert b.advance({}, "fx", ["USDJPY"], 0, 10, fresh()) == {}
        assert b.advance({}, "crypto", COINS, 0, 10, fresh()) == {}

