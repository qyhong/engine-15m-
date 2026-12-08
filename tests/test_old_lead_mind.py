# -*- coding: utf-8 -*-
"""H152, the old-Lead shadow mind (engine15/old_lead_mind.py), on planted inputs with the engine's own fits. No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_old_lead_mind.py

What is held here: the mind's intercepts ARE what leanprep gives with the centring off, whether the prep's fits come
centred (live since v5.2.17) or not, and so are its odds; it shares the centred mind's readings-times-weights without
changing either mind's numbers; the book starts flat, resumes exactly, is the trail rule and writes only its own keys;
both minds keep each setup's opening Lead and R; nothing published reads it.
"""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import centred_mind as cm, leanprep, model, old_lead_mind as ol, shadows  # noqa: E402
from test_centred_mind import FIT, fitted  # noqa: E402
from test_regime_trust import ASSETS, fresh, planted  # noqa: E402


def live_now(prep, tmp_path, tag="on"):
    """The prep as the live crypto step builds it since v5.2.17: the same fits with the centring ON in prep["models"]."""
    cfg = dict(prep["cfg"], centred_prior=True, **FIT)
    n, b = len(prep["times"]), prep["birth_idx"]
    _p, models, _ = leanprep.walk_forward_cached(prep["X"], prep["ready"], prep["y"], cfg, b, cm._floor(prep, cfg), n,
                                                 str(tmp_path / ("fits_" + tag)))
    return dict(prep, cfg=cfg, models=models, lean_lo=b)


def test_level_takes_a_centred_fit_back_and_leaves_a_level_one_alone():
    rng = np.random.RandomState(2)
    W = rng.normal(0, 1, (2, 4))
    W[:, 0] = W[:, 0].mean()                                     # what even_prior leaves
    Wc = model.centre_intercepts(W, np.abs(rng.normal(1, 0.3, 3)))
    assert abs(Wc[0, 0] - Wc[1, 0]) > 1e-3
    back = ol.level(Wc)
    assert np.allclose(back, W, atol=1e-14) and np.isclose(back[:, 0].sum(), Wc[:, 0].sum())
    assert np.array_equal(ol.level(W), W) and np.array_equal(ol.level(back), back)
    assert ol.intercepts({"even_prior": True}) is ol.level
    with pytest.raises(ValueError):
        ol.intercepts({"even_prior": False})


def test_the_intercepts_are_leanpreps_with_the_centring_off_either_way(tmp_path):
    base = planted(n=700, birth=100)
    off = fitted(base, tmp_path, "off")                          # leanprep with centred_prior off: the pre-v5.2.17 engine
    on = live_now(base, tmp_path)                                # the live prep today: fits already centred
    assert len(off["models"]) == len(on["models"]) > 2
    moved = 0
    for (s0, w_off, _r0), (s1, w_on, _r1) in zip(off["models"], on["models"]):
        assert s0 == s1
        for v in model.VOICES:
            moved += int(not np.allclose(w_on[v][:, 0], w_off[v][:, 0], atol=1e-9))
            assert np.allclose(ol.level(w_on[v]), w_off[v], atol=1e-12), v     # from centred fits: the old intercepts
            assert np.array_equal(ol.level(w_off[v]), w_off[v]), v             # from raw fits: untouched
    assert moved                                                 # the centring did move intercepts in this fixture
    n = len(base["times"])
    for prep in (on, off):                                       # and so the odds are the old engine's, to the last digit
        r0, od = ol.odds(prep, ASSETS, n, window=n)
        assert r0 == int(off["models"][0][0])
        for a in ASSETS:
            assert np.allclose(od[a], off["odds"][a][r0:n], atol=1e-12, equal_nan=True)
    _r, cen = cm.odds(on, ASSETS, n, window=n)
    assert any(np.nanmax(np.abs(cen[a] - off["odds"][a][r0:n])) > 1e-6 for a in ASSETS)   # the centred Lead is another


class Unread:
    shape = (0, 0)

    def __getitem__(self, key):
        raise AssertionError("the readings were read again")


def test_the_two_minds_share_the_readings_and_keep_their_own_numbers(tmp_path):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    n = len(prep["times"])
    _r, cen_alone = cm.odds(prep, ASSETS, n, window=n)
    _r, old_alone = ol.odds(prep, ASSETS, n, window=n)
    share, cache = {}, {}
    _r, cen = cm.odds(prep, ASSETS, n, cache=cache, window=n, share=share)
    assert share["key"][1:3] == (n, _r)
    real = dict(prep["X"])
    for a in ASSETS:                                             # the second mind must not need the readings at all
        prep["X"][a] = Unread()
    try:
        _r, old = ol.odds(prep, ASSETS, n, window=n, share=share)
        _r, cen2 = cm.odds(prep, ASSETS, n, cache=cache, window=n, share=share)      # (its averages are cached)
    finally:
        prep["X"].update(real)
    for a in ASSETS:
        assert np.array_equal(cen[a], cen_alone[a], equal_nan=True) and np.array_equal(cen2[a], cen[a], equal_nan=True)
        assert np.array_equal(old[a], old_alone[a], equal_nan=True)
    _r, other = ol.odds(prep, ASSETS, n - 1, window=n, share=share)                  # another bar: the memo is not used
    assert share["key"][1] == n - 1
    for a in ASSETS:
        assert np.allclose(other[a], old_alone[a][:-1], atol=1e-12, equal_nan=True)


def test_the_book_starts_flat_resumes_exactly_is_the_trail_rule_and_writes_only_its_own(tmp_path, monkeypatch):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    seen = []
    real = shadows.run

    def spy(*a, **k):
        seen.append(k.get("rule"))
        return real(*a, **k)
    one, two = fresh(), fresh()
    c_one = ol.advance(prep, "crypto", ASSETS, 300, 700, one)
    c_a = ol.advance(prep, "crypto", ASSETS, 300, 520, two)
    monkeypatch.setattr(shadows, "run", spy)
    c_b = ol.advance(prep, "crypto", ASSETS, 300, 700, two)
    assert seen and all(r == {"trail": True, "early": True} for r in seen)
    assert set(one["books"]) - set(fresh()["books"]) == {ol.NAME} and set(one["books"][ol.NAME]) == set(ASSETS)
    assert set(one) <= {"version", "groups", "books", "late_starts"}             # no cache, nothing of the centred mind's
    assert set(one["late_starts"]) == {ol.NAME}
    for a in ASSETS:
        x, y = one["books"][ol.NAME][a], two["books"][ol.NAME][a]
        for k in ("pos", "why_in", "stats"):
            assert x[k] == y[k], k
        assert abs(x["eq"] - y["eq"]) <= 1e-6 * max(1.0, abs(x["eq"]))
        ls = one["late_starts"][ol.NAME][a]
        assert ls["ms"] == shadows._ms(prep["times"][300]) and ls["yard"] == "b_trail_setups"
        n1 = len(c_one.get((ol.NAME, a), []))
        n2 = len(c_a.get((ol.NAME, a), [])) + len(c_b.get((ol.NAME, a), []))
        assert n1 == n2 == x["stats"]["n"]
        assert ol.view_extra(x) == {"label": ol.LABEL, "old_lead_pts": x["mind"]["lead_pts"]}


@pytest.mark.parametrize("mod", [ol, cm])
def test_each_setup_keeps_its_opening_lead_and_its_r(tmp_path, mod):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    n = 700
    one, two = fresh(), fresh()
    c_one = mod.advance(prep, "crypto", ASSETS, 300, n, one)
    for stop in (430, 431, 520, 521, 610, n):                    # the same days in six steps (a fill right after a step too)
        mod.advance(prep, "crypto", ASSETS, 300, stop, two)
    r0, od = (ol.odds(prep, ASSETS, n) if mod is ol else cm.odds(prep, ASSETS, n))
    tms = shadows.data.to_ms(prep["times"])
    total = 0
    for a in ASSETS:
        m1, m2 = one["books"][mod.NAME][a]["mind"], two["books"][mod.NAME][a]["mind"]
        tr = c_one.get((mod.NAME, a))
        rows = [] if tr is None else list(tr.itertuples(index=False))
        assert len(m1["setups"]) == len(rows) == len(m2["setups"])
        total += len(rows)
        for s, t, s2 in zip(m1["setups"], rows, m2["setups"]):
            k = int(t.i_in) - 1                                  # the close that decided it (one run: i_in is the bar held from)
            want = int(t.side) * (od[a][k - r0, 1] - od[a][k - r0, 2]) * 100.0
            assert s["side"] == int(t.side) and s["t_in_ms"] == int(t.t_in_ms) and s["t_out_ms"] == int(t.t_out_ms)
            assert tms[k] < s["t_in_ms"] <= tms[k] + shadows.CFG["bar_ms"]
            assert abs(s["lead_pts"] - want) < 1e-9 and abs(s["r"] - float(t.r_mult)) < 1e-12
            assert (s2["t_in_ms"], s2["t_out_ms"], s2["side"]) == (s["t_in_ms"], s["t_out_ms"], s["side"])
            assert abs(s2["lead_pts"] - s["lead_pts"]) < 1e-9 and abs(s2["r"] - s["r"]) < 1e-9
        st = one["books"][mod.NAME][a]
        if st["pos"]:
            assert m1["open"]["t_in_ms"] == st["t_in_ms"] and m1["open"]["side"] == st["pos"]
            assert abs(m1["open"]["lead_pts"] - m2["open"]["lead_pts"]) < 1e-9
        else:
            assert m1["open"] is None and m2["open"] is None
    assert total >= 4                                            # the fixture does trade


def test_a_setup_older_than_the_record_has_no_lead_rather_than_a_recomputed_one(tmp_path):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    sst = fresh()
    cm.advance(prep, "crypto", ASSETS, 300, 520, sst)
    held = [a for a in ASSETS if sst["books"][cm.NAME][a]["pos"]]
    assert held                                                  # (the fixture holds a setup at bar 520)
    for a in held:                                               # a book saved by the engine before this record existed
        m = sst["books"][cm.NAME][a]["mind"]
        for k in ("open", "setups", "last_lead"):
            del m[k]
    closed = cm.advance(prep, "crypto", ASSETS, 300, 700, sst)
    for a in held:
        assert len(closed[(cm.NAME, a)])
        first = sst["books"][cm.NAME][a]["mind"]["setups"][0]
        assert first["lead_pts"] is None and first["r"] is not None


def test_both_minds_run_in_the_shadow_step_and_a_failure_of_this_one_stops_nothing(tmp_path, monkeypatch):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    del prep["lean_lo"]                                          # the planted prep is full length (the other books read it)
    names = list(shadows.MINDS)
    assert names.index(ol.NAME) > names.index(cm.NAME)           # after the centred mind, whose work it reuses
    sst, said = fresh(), []
    shadows.advance(prep, "crypto", ASSETS, 640, sst, start_lo=600, log=said.append)
    shadows.advance(prep, "crypto", ASSETS, 700, sst, log=said.append)
    assert set(sst["books"][ol.NAME]) == set(sst["books"][cm.NAME]) == set(ASSETS)
    assert any(ol.NAME in s and "H152" in s for s in said)
    monkeypatch.setattr(ol, "level", lambda W: 1 / 0)
    sst2, said2 = fresh(), []
    shadows.advance(prep, "crypto", ASSETS, 640, sst2, start_lo=600, log=said2.append)
    assert ol.NAME not in sst2["books"] and set(sst2["books"][cm.NAME]) == set(ASSETS)
    assert any("shadow mind %s failed" % ol.NAME in s for s in said2)
    for name in sst2["books"]:                                   # every other book is exactly what it was with the mind working
        first = fresh()
        shadows.advance(prep, "crypto", ASSETS, 640, first, start_lo=600)
        assert sst2["books"][name] == first["books"][name], name


def test_it_runs_on_btc_and_eth_only_and_nothing_published_reads_it():
    from engine15 import setups, setups_voice, signals, vault_feed
    assert ol.ASSETS == ("BTCUSDT", "ETHUSDT") and ol.NAME in shadows.MINDS and ol.NAME == "m_old_lead_trail"
    assert ol.advance({}, "metals", ["XAUUSD", "XAGUSD"], 0, 10, fresh()) == {}
    assert ol.NAME not in (setups.BOOK, setups.TRAIL_BOOK, signals.BOOK) and ol.NAME not in setups_voice.BOOKS.values()
    src = open(vault_feed.__file__, encoding="utf-8").read()
    assert ol.NAME not in src and "old_lead" not in src
    assert "NOT passed" in ol.TITLE and "paper only" in ol.TITLE
    assert ol.RULE == cm.RULE == {"trail": True, "early": True} and ol.YARD == cm.YARD


def test_a_prep_without_fitted_cards_leaves_the_state_untouched():
    sst = fresh()
    prep = planted(n=200, birth=60)                              # no "models": a replay's or a test's prep
    assert ol.advance(prep, "crypto", ASSETS, 100, 200, sst) == {}
    assert sst == fresh()
