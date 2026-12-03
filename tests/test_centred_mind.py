# -*- coding: utf-8 -*-
"""H133, the centred-lean shadow mind (engine15/centred_mind.py), on planted inputs with the engine's own fits. No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_centred_mind.py

What is held here: a card is even between up and down at its training-average reading and the "neither" odds stay; with
the centring switched off the mind's odds ARE the live engine's (the same trust and mixing); nothing reads the future;
the book starts flat, resumes exactly and is the trail rule; nothing published reads it.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import centred_mind as cm, leanprep, model, shadows  # noqa: E402
from test_regime_trust import ASSETS, cut_prep, fresh, planted  # noqa: E402

FIT = dict(refit_every=96, train_days=3, train_step=4, min_train_rows=60)


def fitted(prep, tmp_path, tag="a"):
    """The prep with the engine's own weekly fits (leanprep.walk_forward_cached) and its own trust and odds."""
    cfg = dict(prep["cfg"], **FIT)
    n, b = len(prep["times"]), prep["birth_idx"]
    probs, models, _ = leanprep.walk_forward_cached(prep["X"], prep["ready"], prep["y"], cfg, b, cm._floor(prep, cfg), n,
                                                    str(tmp_path / ("fits_" + tag)))
    out = dict(prep, cfg=cfg, probs=probs, models=models, lean_lo=b)
    trust = leanprep.trust_tail(probs, prep["y"], prep["res"], cfg, b, n)
    votes = np.array([1.0 if v in cfg["voting"] else 0.0 for v in model.VOICE_NAMES])
    trust = model.cap_shares(trust * votes / (trust * votes).sum(axis=1, keepdims=True), cfg.get("trust_cap"))
    odds = {}
    for a in ASSETS:
        Xa = np.asarray(prep["X"][a][b:n])
        speaks = np.stack([(np.abs(Xa[:, model._COLS[v]]).sum(axis=1) > 0) if model._COLS[v] else np.zeros(n - b, bool)
                           for v in model.VOICE_NAMES], axis=1)
        w = trust * speaks
        tot = w.sum(axis=1, keepdims=True)
        w = model.cap_shares(np.where(tot > 0, w / np.where(tot > 0, tot, 1.0), trust), cfg.get("trust_cap"))
        o = np.full((n, 3), np.nan)
        o[b:] = model.mix(probs[a].arr, w)
        odds[a] = o
    out["odds"] = odds
    return out


def test_a_card_is_even_at_its_average_reading_and_neither_stays():
    rng = np.random.RandomState(1)
    X = np.abs(rng.normal(1.0, 0.3, (3000, 3)))                  # a reading that is never negative
    y = np.where(rng.rand(3000) < 0.5, 1, 2)
    W = model.fit_softmax(X, y, l2=10.0)
    W[:, 0] = W[:, 0].mean()                                     # what even_prior leaves
    xbar = X.mean(axis=0)
    p0 = model.predict(W, xbar[None, :])[0]
    Wc = cm.centre(W, xbar)
    p1 = model.predict(Wc, xbar[None, :])[0]
    assert abs(p0[1] - p0[2]) > 1e-3                             # the standing lean the fix removes
    assert abs(p1[1] - p1[2]) < 1e-12
    assert np.isclose(Wc[:, 0].sum(), W[:, 0].sum()) and np.allclose(Wc[:, 1:], W[:, 1:])
    base = np.zeros((2, 1))
    assert np.array_equal(cm.centre(base, np.zeros(0)), base)    # the base voice reads nothing


def test_without_the_centring_the_minds_odds_are_the_live_engines(tmp_path, monkeypatch):
    prep = fitted(planted(n=700, birth=100), tmp_path)
    n = len(prep["times"])
    monkeypatch.setattr(cm, "centre", lambda W, xbar: np.array(W, dtype=float, copy=True))
    r0, od = cm.odds(prep, ASSETS, n, window=n)
    assert r0 == int(prep["models"][0][0])                       # before the first fit there are no calls
    for a in ASSETS:
        assert np.allclose(od[a], prep["odds"][a][r0:n], atol=1e-12, equal_nan=True)


def test_the_centred_odds_differ_and_read_no_future(tmp_path):
    base = planted(n=700, birth=100)
    full = fitted(base, tmp_path, "full")
    n = len(full["times"])
    cache = {}
    r0, od = cm.odds(full, ASSETS, n, cache=cache, window=n)
    assert any(np.nanmax(np.abs(od[a] - full["odds"][a][r0:n])) > 1e-6 for a in ASSETS)
    assert cache and all(len(v) == full["X"]["BTCUSDT"].shape[1] for v in cache.values())
    cut = 520
    part = fitted(cut_prep(base, cut), tmp_path, "cut")
    r1, od1 = cm.odds(part, ASSETS, cut, window=n)
    assert r1 == r0
    for a in ASSETS:
        assert np.allclose(od1[a], od[a][:cut - r0], atol=1e-12, equal_nan=True)


def test_the_window_only_drops_old_losses(tmp_path):
    prep = fitted(planted(n=700, birth=100), tmp_path)
    n = len(prep["times"])
    _r, od = cm.odds(prep, ASSETS, n, window=n)
    r2, od2 = cm.odds(prep, ASSETS, n, window=400)
    assert r2 == 300
    for a in ASSETS:
        assert np.nanmax(np.abs(od2[a][-50:] - od[a][-50:])) < 0.05     # the same picture once the window has filled


def test_the_book_starts_flat_resumes_exactly_and_is_the_trail_rule(tmp_path, monkeypatch):
    prep = fitted(planted(n=700, birth=100), tmp_path)
    monkeypatch.setattr(cm, "WINDOW", 700)
    seen = []
    real = shadows.run

    def spy(*a, **k):
        seen.append(k.get("rule"))
        return real(*a, **k)
    one, two = fresh(), fresh()
    c_one = cm.advance(prep, "crypto", ASSETS, 300, 700, one)
    c_a = cm.advance(prep, "crypto", ASSETS, 300, 520, two)
    monkeypatch.setattr(shadows, "run", spy)
    c_b = cm.advance(prep, "crypto", ASSETS, 300, 700, two)
    assert seen and all(r == {"trail": True, "early": True} for r in seen)
    assert set(one["books"][cm.NAME]) == set(ASSETS)
    for a in ASSETS:
        x, y = one["books"][cm.NAME][a], two["books"][cm.NAME][a]
        for k in ("pos", "why_in", "stats"):
            assert x[k] == y[k], k
        assert abs(x["eq"] - y["eq"]) <= 1e-6 * max(1.0, abs(x["eq"]))
        ls = one["late_starts"][cm.NAME][a]
        assert ls["ms"] == shadows._ms(prep["times"][300]) and ls["main_eq"] == shadows.START_EQUITY
        n1 = len(c_one.get((cm.NAME, a), []))
        n2 = len(c_a.get((cm.NAME, a), [])) + len(c_b.get((cm.NAME, a), []))
        assert n1 == n2 == x["stats"]["n"]
    assert set(one) <= {"version", "groups", "books", "late_starts", "centred_mind"}


def test_it_runs_on_btc_and_eth_only_and_nothing_published_reads_it():
    from engine15 import setups, setups_voice, signals, vault_feed
    assert cm.ASSETS == ("BTCUSDT", "ETHUSDT") and cm.NAME in shadows.MINDS
    assert cm.advance({}, "metals", ["XAUUSD", "XAGUSD"], 0, 10, fresh()) == {}
    assert cm.NAME not in (setups.BOOK, setups.TRAIL_BOOK, signals.BOOK) and cm.NAME not in setups_voice.BOOKS.values()
    src = open(vault_feed.__file__, encoding="utf-8").read()
    assert cm.NAME not in src and "centred_mind" not in src
    assert "NOT passed" in cm.TITLE and "paper only" in cm.TITLE


def test_a_prep_without_fitted_cards_leaves_the_state_untouched():
    sst = fresh()
    prep = planted(n=200, birth=60)                              # no "models": a replay's or a test's prep
    assert cm.advance(prep, "crypto", ASSETS, 100, 200, sst) == {}
    assert sst == fresh()
