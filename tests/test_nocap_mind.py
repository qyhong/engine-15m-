# -*- coding: utf-8 -*-
"""H156, the no-cap shadow mind (engine15/nocap_mind.py), on planted inputs with the engine's own fits. No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_nocap_mind.py

What is held here: centred_mind.odds with the switch at its default is the centred mind's odds exactly as before (both
cap calls made), and the no-cap mind is the same odds with both calls skipped and nothing else changed; the book
starts flat, resumes exactly, is the trail rule, keeps stop / opened_utc / as_of_utc and writes only its own keys; a
throw inside it stops nothing; nothing published reads it.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import centred_mind as cm, model, nocap_mind as nc, shadows  # noqa: E402
from test_old_lead_mind import live_now  # noqa: E402
from test_regime_trust import ASSETS, fresh, planted  # noqa: E402


def sharp(tmp_path):
    """The live-shaped prep with a learner quick enough that one card does lead above 40% in 700 planted bars (at the
    live rate every card stays near an equal share here, and the cap would have nothing to do)."""
    prep = live_now(planted(n=700, birth=100), tmp_path)
    return dict(prep, cfg=dict(prep["cfg"], trust_eta=20.0))


def test_the_switch_at_its_default_is_the_centred_minds_odds(tmp_path, monkeypatch):
    prep = sharp(tmp_path)
    n = len(prep["times"])
    assert prep["cfg"]["trust_cap"] == 0.40
    calls = []
    real = model.cap_shares
    monkeypatch.setattr(model, "cap_shares", lambda w, cap: calls.append(cap) or real(w, cap))
    r0, plain = cm.odds(prep, ASSETS, n, window=n)
    assert calls == [0.40] * (1 + len(ASSETS))                   # the trust once, then each market's mixing
    del calls[:]
    info = {}
    r1, on = cm.odds(prep, ASSETS, n, window=n, cap=True, info=info)
    assert r1 == r0 and calls == [0.40] * (1 + len(ASSETS))
    del calls[:]
    lead = {}
    r2, off = nc.odds(prep, ASSETS, n, window=n, info=lead)
    assert r2 == r0 and calls == []                              # H156: neither call is made
    acted = 0
    for a in ASSETS:
        assert np.array_equal(plain[a], on[a], equal_nan=True)   # the default IS today's behaviour, to the last bit
        assert np.nanmax(info[a]) <= 0.40 + 1e-9                 # under the cap no card holds more
        above = lead[a] > 0.40 + 1e-9
        acted += int(above.sum())
        ok = np.isfinite(plain[a][:, 0])
        assert np.allclose(off[a][ok & ~above].sum(axis=1), 1.0)
        assert np.array_equal(np.isfinite(off[a]), np.isfinite(plain[a]))
    assert acted                                                 # the fixture has sessions where the cap acts
    assert any(np.nanmax(np.abs(off[a] - plain[a])) > 1e-6 for a in ASSETS)


def test_without_a_cap_in_the_config_the_two_minds_are_one(tmp_path):
    prep = sharp(tmp_path)
    prep = dict(prep, cfg=dict(prep["cfg"], trust_cap=None))
    n = len(prep["times"])
    _r, capped = cm.odds(prep, ASSETS, n, window=n)
    _r, free = nc.odds(prep, ASSETS, n, window=n)
    for a in ASSETS:                                             # so the cap is the ONLY thing the switch changes
        assert np.array_equal(capped[a], free[a], equal_nan=True)


def test_the_book_starts_flat_resumes_exactly_and_writes_only_its_own(tmp_path, monkeypatch):
    prep = sharp(tmp_path)
    seen = []
    real = shadows.run

    def spy(*a, **k):
        seen.append(k.get("rule"))
        return real(*a, **k)
    one, two = fresh(), fresh()
    c_one = nc.advance(prep, "crypto", ASSETS, 300, 700, one)
    c_a = nc.advance(prep, "crypto", ASSETS, 300, 520, two)
    monkeypatch.setattr(shadows, "run", spy)
    c_b = nc.advance(prep, "crypto", ASSETS, 300, 700, two)
    assert seen and all(r == {"trail": True, "early": True} for r in seen)
    assert set(one["books"]) == {nc.NAME} and set(one["books"][nc.NAME]) == set(ASSETS)
    assert set(one) <= {"version", "groups", "books", "late_starts"}             # no cache: nothing of the centred mind's
    assert set(one["late_starts"]) == {nc.NAME}
    tms = shadows.data.to_ms(prep["times"])
    for a in ASSETS:
        x, y = one["books"][nc.NAME][a], two["books"][nc.NAME][a]
        for k in ("pos", "why_in", "stats", "opened_utc", "as_of_utc", nc.META):
            assert x[k] == y[k], k
        assert abs(x["eq"] - y["eq"]) <= 1e-6 * max(1.0, abs(x["eq"]))
        ls = one["late_starts"][nc.NAME][a]
        assert ls["ms"] == int(tms[300]) and ls["yard"] == "b_trail_setups" and ls["twin"] == "m_centred_trail"
        assert ls["twin_eq"] is None and ls["twin_trades"] is None               # the centred mind has no book here
        n1 = len(c_one.get((nc.NAME, a), []))
        assert n1 == len(c_a.get((nc.NAME, a), [])) + len(c_b.get((nc.NAME, a), [])) == x["stats"]["n"]
        tr = c_one.get((nc.NAME, a))
        assert tr is None or tr.t_in_ms.min() > tms[300]                         # nothing before its first bar
        assert x["as_of_utc"] == shadows._utc(int(tms[699]) + shadows.CFG["bar_ms"]) and "stop" in x
        assert x["opened_utc"] == (shadows._utc(x["t_in_ms"]) if x["pos"] else None)
        assert (x["stop"] is not None) == bool(x["pos"])
        m = x[nc.META]
        lead = {}
        r0, _od = nc.odds(prep, ASSETS, 700, info=lead)
        assert m["sessions"] == 400 and m["leader_above_cap"] == int((lead[a][300 - r0:] > 0.40 + 1e-9).sum()) > 0
        assert m["leader_share"] == round(float(lead[a][-1]), 4)
        assert nc.view_extra(x) == {"label": nc.LABEL, "nocap_lead_pts": x["mind"]["lead_pts"],
                                    "as_of_utc": x["as_of_utc"]}


def test_beside_the_centred_mind_it_reads_that_minds_averages_and_changes_none_of_its_records(tmp_path, monkeypatch):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    alone, both = fresh(), fresh()
    cm.advance(prep, "crypto", ASSETS, 300, 640, alone)
    cm.advance(prep, "crypto", ASSETS, 300, 640, both)
    monkeypatch.setattr(cm, "training_mean", lambda *a, **k: 1 / 0)              # every average comes from the cache
    nc.advance(prep, "crypto", ASSETS, 300, 640, both)
    assert both["centred_mind"] == alone["centred_mind"] and both["books"][cm.NAME] == alone["books"][cm.NAME]
    assert both["late_starts"][cm.NAME] == alone["late_starts"][cm.NAME]
    for a in ASSETS:
        ls, tw = both["late_starts"][nc.NAME][a], both["books"][cm.NAME][a]
        assert ls["twin_eq"] == tw["equity_marked"] and ls["twin_trades"] == tw["stats"]["n"]
        assert ls["twin_open"] == bool(tw["pos"])


def test_it_runs_in_the_shadow_step_after_the_centred_mind_and_a_failure_stops_nothing(tmp_path, monkeypatch):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    del prep["lean_lo"]                                          # the planted prep is full length (the other books read it)
    names = list(shadows.MINDS)
    assert names.index(nc.NAME) > names.index(cm.NAME)
    sst, said = fresh(), []
    shadows.advance(prep, "crypto", ASSETS, 640, sst, start_lo=600, log=said.append)
    view, _c = shadows.advance(prep, "crypto", ASSETS, 700, sst, log=said.append)
    assert set(sst["books"][nc.NAME]) == set(sst["books"][cm.NAME]) == set(ASSETS)
    assert any(nc.NAME in s and "H156" in s for s in said)
    assert view["books"][nc.NAME]["label"] == nc.LABEL
    monkeypatch.setattr(nc, "odds", lambda *a, **k: 1 / 0)
    sst2, said2 = fresh(), []
    shadows.advance(prep, "crypto", ASSETS, 640, sst2, start_lo=600, log=said2.append)
    assert nc.NAME not in sst2["books"] and set(sst2["books"][cm.NAME]) == set(ASSETS)
    assert any("shadow mind %s failed" % nc.NAME in s for s in said2)
    first = fresh()
    monkeypatch.undo()
    shadows.advance(prep, "crypto", ASSETS, 640, first, start_lo=600)
    for name in sst2["books"]:                                   # every other book is exactly what it is with the mind working
        assert sst2["books"][name] == first["books"][name], name


def test_it_runs_on_btc_and_eth_only_and_nothing_published_reads_it():
    from engine15 import setups, setups_voice, signals, vault_feed
    assert nc.ASSETS == ("BTCUSDT", "ETHUSDT") and nc.NAME in shadows.MINDS and nc.NAME == "m_nocap_trail"
    assert nc.NAME not in shadows.CHALLENGERS
    assert nc.advance({}, "metals", ["XAUUSD", "XAGUSD"], 0, 10, fresh()) == {}
    assert nc.NAME not in (setups.BOOK, setups.TRAIL_BOOK, signals.BOOK) and nc.NAME not in setups_voice.BOOKS.values()
    src = open(vault_feed.__file__, encoding="utf-8").read()
    assert nc.NAME not in src and "nocap" not in src
    assert "NOT passed" in nc.TITLE and "paper only" in nc.TITLE
    assert nc.RULE == cm.RULE == {"trail": True, "early": True} and nc.YARD == cm.YARD and nc.TWIN == cm.NAME


def test_a_prep_without_fitted_cards_leaves_the_state_untouched():
    sst = fresh()
    prep = planted(n=200, birth=60)                              # no "models": a replay's or a test's prep
    assert nc.advance(prep, "crypto", ASSETS, 100, 200, sst) == {}
    assert sst == fresh()
