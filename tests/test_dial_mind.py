# -*- coding: utf-8 -*-
"""H172, the confidence-dial shadow mind (engine15/dial_mind.py), on planted inputs with the engine's own fits. No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_dial_mind.py

What is held here: one call per UTC day, the first strong one; a grade is used from the very session the grader knows it
and not one earlier; the dial falls only while the counted calls were wrong more often than right, returns to 1 and never
goes below a quarter; it grades the Lead before the dial; nothing reads the future; the book starts flat, resumes
exactly, is the trail rule and writes only its own keys; the centred mind's own numbers do not change; a throw inside it
stops nothing; nothing published reads it.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import centred_mind as cm, dial_mind as dm, labels, shadows  # noqa: E402
from test_old_lead_mind import live_now  # noqa: E402
from test_regime_trust import ASSETS, cut_prep, fresh, planted  # noqa: E402

BAR = 900000
DAY0 = 20000 * 86400000                                          # a UTC midnight


def days(n_days):
    """Empty inputs of n_days whole UTC days: no Lead, nothing graded."""
    n = 96 * n_days
    return np.zeros(n), np.zeros(n, np.int8), np.zeros(n, np.int32), DAY0 + BAR * np.arange(n, dtype=np.int64)


def plant(edge, y, res, row, side, right, after):
    edge[row] = 0.07 * side
    y[row] = labels.UP if (side > 0) == right else labels.DOWN
    res[row] = after


def by_hand(edge, y, res, tms, s, half=192):
    """The registered sums at session s, written out call by call."""
    R = W = 0.0
    seen = set()
    for c in range(s + 1):
        if not (edge[c] == edge[c] and abs(edge[c]) >= 0.05) or tms[c] // 86400000 in seen:
            continue
        seen.add(tms[c] // 86400000)
        t = c + int(res[c])
        if t > s or y[c] not in (1, 2):                          # not known at s, or graded NEITHER
            continue
        w = 0.5 ** ((s - t) / half)
        if (edge[c] > 0) == (y[c] == 1):
            R += w
        else:
            W += w
    k = 1.0 if R + W < 2.0 or W <= R else max(0.25, 2 * R / (R + W))
    return R, W, k


# ------------------------------------------------------------------ the rule
def test_the_registered_constants():
    assert (dm.STRONG, dm.HALF_LIFE, dm.MIN_SCORE, dm.FLOOR) == (0.05, 192, 2.0, 0.25)


def test_one_call_a_utc_day_and_it_is_the_first_strong_one():
    e, y, r, t = days(3)
    plant(e, y, r, 10, 1, True, 5)
    e[4] = 0.0499                                                # not strong
    plant(e, y, r, 11, -1, False, 5)                             # the same day: not counted
    plant(e, y, r, 95, -1, False, 5)                             # the day's last bar: still the same day
    plant(e, y, r, 96, -1, False, 30)                            # the next day's first bar (00:00 UTC by its open time)
    e[192 + 3], y[192 + 3], r[192 + 3] = 0.05, labels.NEITHER, 40   # exactly 5 points is strong; graded NEITHER ...
    plant(e, y, r, 192 + 8, 1, True, 5)                          # ... so this later one is not counted in its place
    c, known, right = dm.counted_calls(e, y, r, t)
    assert c.tolist() == [10, 96] and known.tolist() == [15, 126] and right.tolist() == [True, False]


def test_a_grade_counts_from_the_session_it_is_known_and_not_one_earlier():
    e, y, r, t = days(4)
    plant(e, y, r, 5, 1, False, 90)                              # known at 95
    plant(e, y, r, 100, 1, False, 40)                            # known at 140
    k, R, W, _c = dm.dial(e, y, r, t)
    assert W[94] == 0.0 and W[95] == 1.0 and abs(W[95 + 192] - by_hand(e, y, r, t, 95 + 192)[1]) < 1e-12
    assert W[139] == 0.5 ** (44 / 192) and W[140] == 1.0 + 0.5 ** (45 / 192)
    assert (k == 1.0).all()                                      # under 2.0 of evidence the dial never acts
    r[100] = len(e) - 100                                        # the grade would be known one bar after the last row
    assert dm.counted_calls(e, y, r, t)[0].tolist() == [5]
    r[100] = len(e) - 101                                        # at the last row: known there, and only there
    W2 = dm.dial(e, y, r, t)[2]
    assert dm.counted_calls(e, y, r, t)[0].tolist() == [5, 100]
    assert W2[-1] - W2[-2] > 0.9


def test_the_dial_falls_on_wrong_calls_has_a_floor_and_returns_to_one():
    e, y, r, t = days(30)
    for d in range(4):
        plant(e, y, r, 96 * d, 1, False, 20)                     # four wrong days
    for d in range(4, 9):
        plant(e, y, r, 96 * d, -1, True, 20)                     # then five right ones
    k, R, W, _c = dm.dial(e, y, r, t)
    third = 96 * 2 + 20
    assert (k[:third] == 1.0).all() and k[third] == 0.25         # 1 + 0.707 + 0.5 of wrong, nothing right: the floor
    assert k[third + 28] == 1.0 and W[third + 28] < 2.0          # three wrong calls alone: below 2.0 again 7 hours on
    fourth = 96 * 3 + 20
    assert k[fourth] == 0.25                                     # the fourth wrong day takes it down again
    last = np.flatnonzero(k < 1)[-1]
    assert 96 * 4 + 20 < last < 96 * 8 + 20 and (k[last + 1:] == 1.0).all()      # the right days bring it back, for good
    assert W[last] > R[last] and (W[last + 1] <= R[last + 1] or R[last + 1] + W[last + 1] < 2.0)
    assert ((k >= 0.25) & (k <= 1.0)).all() and ((k > 0.25) & (k < 1.0)).any()
    # wrong calls that nothing follows age out by themselves
    e2, y2, r2, t2 = days(30)
    for d in range(4):
        plant(e2, y2, r2, 96 * d, 1, False, 20)
    k2, R2, W2, _c = dm.dial(e2, y2, r2, t2)
    out = np.flatnonzero(k2 < 1)[-1] + 1
    assert W2[out] < 2.0 <= W2[out - 1] and (k2[out:] == 1.0).all()


def test_the_dial_is_the_registered_sum_at_every_session():
    rng = np.random.RandomState(3)
    e, _y, _r, t = days(20)
    n = len(e)
    e = np.where(rng.rand(n) < 0.1, rng.choice([-0.06, 0.08], n), rng.uniform(-0.04, 0.04, n))
    e[rng.rand(n) < 0.02] = np.nan
    r = rng.randint(1, 97, n)
    y = np.where(np.arange(n) + r < n, rng.choice([0, 1, 2], n), -1)
    for half in (192, 480):
        k, R, W, _c = dm.dial(e, y, r, t, half=half)
        assert (k < 1).any() and (k == 1).any()
        for s in range(0, n, 7):
            hr, hw, hk = by_hand(e, y, r, t, s, half)
            assert abs(R[s] - hr) < 1e-9 and abs(W[s] - hw) < 1e-9 and abs(k[s] - hk) < 1e-9
    for s in (400, 1111, 1700):                                  # cut there: what is later changes nothing up to s
        yc = np.where(np.arange(s + 1) + r[:s + 1] <= s, y[:s + 1], -1)
        kc = dm.dial(e[:s + 1], yc, r[:s + 1], t[:s + 1])[0]
        assert np.array_equal(kc, dm.dial(e, y, r, t)[0][:s + 1])


def test_the_dialled_odds_shrink_the_lead_and_leave_neither():
    o = np.array([[0.5, 0.3, 0.2], [0.5, 0.3, 0.2], [0.4, 0.1, 0.5], [np.nan] * 3])
    z = dm.turn(o, np.array([1.0, 0.5, 0.25, 0.5]))
    assert np.array_equal(z[0], o[0]) and np.isnan(z[3]).all()
    assert np.allclose(z[1], [0.5, 0.275, 0.225]) and np.allclose(z[2], [0.4, 0.25, 0.35])
    assert np.allclose(z[:3, 1] - z[:3, 2], np.array([1, 0.5, 0.25]) * (o[:3, 1] - o[:3, 2]))
    assert np.allclose(z[:3].sum(axis=1), 1.0) and o[1, 1] == 0.3                # the input is not written


# ------------------------------------------------------------------ the mind
def test_with_the_dial_at_one_it_is_the_centred_mind_and_else_only_the_lead_shrinks(tmp_path, monkeypatch):
    prep = live_now(planted(n=900, birth=100), tmp_path)
    n = len(prep["times"])
    r0, plain = cm.odds(prep, ASSETS, n, window=n)
    monkeypatch.setattr(dm, "STRONG", 9.0)                       # no strong call: the dial has nothing to count
    r1, same = dm.odds(prep, ASSETS, n, window=n)
    assert r1 == r0 and all(np.array_equal(same[a], plain[a], equal_nan=True) for a in ASSETS)
    monkeypatch.setattr(dm, "STRONG", 0.001)
    info = {}
    _r, od = dm.odds(prep, ASSETS, n, window=n, info=info)
    tms = shadows.data.to_ms(prep["times"])
    low = 0
    for a in ASSETS:
        k = info[a]["k"]
        edge = plain[a][:, 1] - plain[a][:, 2]
        assert np.array_equal(info[a]["edge"], edge, equal_nan=True)             # it grades the Lead BEFORE the dial
        assert np.array_equal(k, dm.dial(edge, prep["y"][a][r0:], prep["res"][a][r0:], tms[r0:])[0])
        assert np.allclose(od[a][:, 1] - od[a][:, 2], k * edge, equal_nan=True, atol=1e-12)
        assert np.array_equal(od[a][:, 0], plain[a][:, 0], equal_nan=True)
        assert np.array_equal(od[a][k == 1], plain[a][k == 1], equal_nan=True)
        low += int((k < 1).sum())
    assert low                                                   # the fixture has sessions where the dial acts


def test_the_minds_odds_read_no_future(tmp_path, monkeypatch):
    monkeypatch.setattr(dm, "STRONG", 0.001)
    base = planted(n=900, birth=100)
    full, part = live_now(base, tmp_path, "full"), live_now(cut_prep(base, 700), tmp_path, "cut")
    info = {}
    r0, od = dm.odds(full, ASSETS, 900, window=900, info=info)
    r1, od1 = dm.odds(part, ASSETS, 700, window=900)
    assert r1 == r0 and any((info[a]["k"][:700 - r0] < 1).any() for a in ASSETS)
    for a in ASSETS:
        assert np.allclose(od1[a], od[a][:700 - r0], atol=1e-12, equal_nan=True)


def test_the_book_starts_flat_resumes_exactly_and_writes_only_its_own(tmp_path, monkeypatch):
    monkeypatch.setattr(dm, "STRONG", 0.001)
    prep = live_now(planted(n=900, birth=100), tmp_path)
    seen = []
    real = shadows.run

    def spy(*a, **k):
        seen.append(k.get("rule"))
        return real(*a, **k)
    one, two = fresh(), fresh()
    c_one = dm.advance(prep, "crypto", ASSETS, 300, 900, one)
    c_a = dm.advance(prep, "crypto", ASSETS, 300, 620, two)
    monkeypatch.setattr(shadows, "run", spy)
    c_b = dm.advance(prep, "crypto", ASSETS, 300, 900, two)
    assert seen and all(r == {"trail": True, "early": True} for r in seen)
    assert set(one["books"]) == {dm.NAME} and set(one["books"][dm.NAME]) == set(ASSETS)
    assert set(one) <= {"version", "groups", "books", "late_starts"}             # no state of its own beyond its book
    assert set(one["late_starts"]) == {dm.NAME}
    tms = shadows.data.to_ms(prep["times"])
    info = {}
    r0, od = dm.odds(prep, ASSETS, 900, info=info)
    for a in ASSETS:
        x, y = one["books"][dm.NAME][a], two["books"][dm.NAME][a]
        for k in ("pos", "why_in", "stats", "opened_utc", "as_of_utc", dm.META):
            assert x[k] == y[k], k
        assert abs(x["eq"] - y["eq"]) <= 1e-6 * max(1.0, abs(x["eq"]))
        ls = one["late_starts"][dm.NAME][a]
        assert ls["ms"] == int(tms[300]) and ls["yard"] == "b_trail_setups" and ls["twin"] == "m_centred_trail"
        assert ls["twin_eq"] is None and ls["twin_trades"] is None               # the centred mind has no book here
        n1 = len(c_one.get((dm.NAME, a), []))
        assert n1 == len(c_a.get((dm.NAME, a), [])) + len(c_b.get((dm.NAME, a), [])) == x["stats"]["n"]
        tr = c_one.get((dm.NAME, a))
        assert tr is None or tr.t_in_ms.min() > tms[300]                         # nothing before its first bar
        assert x["opened_utc"] == (shadows._utc(x["t_in_ms"]) if x["pos"] else None)
        d, k = x[dm.META], info[a]["k"]
        low = np.flatnonzero(k[300 - r0:] < 1)
        assert d["sessions"] == 600 and d["below_one"] == len(low) and d["k"] == round(float(k[-1]), 4)
        assert d["lowest"] == (round(float(k[300 - r0:].min()), 4) if len(low) else 1.0)
        assert d["first_below_utc"] == (shadows._utc(int(tms[300 + low[0]]) + BAR) if len(low) else None)
        assert x["mind"]["lead_pts"] == round(float(od[a][-1, 1] - od[a][-1, 2]) * 100, 2)        # the dialled Lead
        assert dm.view_extra(x) == {"label": dm.LABEL, "dial": d["k"], "lead_before_dial_pts": d["lead_before_pts"],
                                    "dialled_lead_pts": x["mind"]["lead_pts"], "as_of_utc": x["as_of_utc"]}
    assert any(one["books"][dm.NAME][a][dm.META]["below_one"] for a in ASSETS)


def test_beside_the_centred_mind_it_reads_that_minds_averages_and_changes_none_of_its_records(tmp_path, monkeypatch):
    monkeypatch.setattr(dm, "STRONG", 0.001)
    prep = live_now(planted(n=900, birth=100), tmp_path)
    alone, both = fresh(), fresh()
    cm.advance(prep, "crypto", ASSETS, 300, 800, alone)
    cm.advance(prep, "crypto", ASSETS, 300, 800, both)
    real = cm.training_mean
    monkeypatch.setattr(cm, "training_mean", lambda *a, **k: 1 / 0)              # every average comes from the cache
    dm.advance(prep, "crypto", ASSETS, 300, 800, both)
    monkeypatch.setattr(cm, "training_mean", real)
    assert both["centred_mind"] == alone["centred_mind"] and both["books"][cm.NAME] == alone["books"][cm.NAME]
    assert both["late_starts"][cm.NAME] == alone["late_starts"][cm.NAME]
    cm.advance(prep, "crypto", ASSETS, 300, 900, alone)          # ... nor of its next step
    cm.advance(prep, "crypto", ASSETS, 300, 900, both)
    assert both["books"][cm.NAME] == alone["books"][cm.NAME] and both["centred_mind"] == alone["centred_mind"]
    for a in ASSETS:
        ls = both["late_starts"][dm.NAME][a]
        assert ls["twin"] == cm.NAME and ls["twin_eq"] is not None and isinstance(ls["twin_open"], bool)


def test_it_runs_in_the_shadow_step_after_the_centred_mind_and_a_failure_stops_nothing(tmp_path, monkeypatch):
    prep = live_now(planted(n=700, birth=100), tmp_path)
    del prep["lean_lo"]                                          # the planted prep is full length (the other books read it)
    names = list(shadows.MINDS)
    assert names.index(dm.NAME) > names.index(cm.NAME)
    sst, said = fresh(), []
    shadows.advance(prep, "crypto", ASSETS, 640, sst, start_lo=600, log=said.append)
    view, _c = shadows.advance(prep, "crypto", ASSETS, 700, sst, log=said.append)
    assert set(sst["books"][dm.NAME]) == set(sst["books"][cm.NAME]) == set(ASSETS)
    assert any(dm.NAME in s and "H172" in s for s in said)
    assert view["books"][dm.NAME]["label"] == dm.LABEL
    first = fresh()
    shadows.advance(prep, "crypto", ASSETS, 640, first, start_lo=600)
    monkeypatch.setattr(dm, "odds", lambda *a, **k: 1 / 0)
    sst2, said2 = fresh(), []
    shadows.advance(prep, "crypto", ASSETS, 640, sst2, start_lo=600, log=said2.append)
    assert dm.NAME not in sst2["books"] and set(sst2["books"][cm.NAME]) == set(ASSETS)
    assert any("shadow mind %s failed" % dm.NAME in s for s in said2)
    assert set(first["books"]) - set(sst2["books"]) == {dm.NAME}
    for name in sst2["books"]:                                   # every other book is exactly what it is with the mind working
        assert sst2["books"][name] == first["books"][name], name


def test_it_runs_on_btc_and_eth_only_and_nothing_published_reads_it():
    from engine15 import setups, setups_voice, signals, vault_feed, zh
    assert dm.ASSETS == ("BTCUSDT", "ETHUSDT") and dm.NAME in shadows.MINDS and dm.NAME == "m_dial_trail"
    assert dm.NAME not in shadows.CHALLENGERS
    assert dm.advance({}, "metals", ["XAUUSD", "XAGUSD"], 0, 10, fresh()) == {}
    assert dm.NAME not in (setups.BOOK, setups.TRAIL_BOOK, signals.BOOK) and dm.NAME not in setups_voice.BOOKS.values()
    src = open(vault_feed.__file__, encoding="utf-8").read()
    assert dm.NAME not in src and "dial_mind" not in src
    assert "NOT passed" in dm.TITLE and "paper only" in dm.TITLE
    assert dm.RULE == cm.RULE == {"trail": True, "early": True} and dm.YARD == cm.YARD and dm.TWIN == cm.NAME
    t = zh.load_phrases()
    assert all(p in t for p in zh.patterns_of([dm.TITLE, dm.LABEL]))             # the page has its Chinese


def test_a_prep_without_fitted_cards_leaves_the_state_untouched():
    sst = fresh()
    prep = planted(n=200, birth=60)                              # no "models": a replay's or a test's prep
    assert dm.advance(prep, "crypto", ASSETS, 100, 200, sst) == {}
    assert sst == fresh()
