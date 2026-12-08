# -*- coding: utf-8 -*-
"""H133's live switch, CFG["centred_prior_groups"] (leanprep.walk_forward_cached with cfg["centred_prior"]): off for
every group in the shipped code until the owner's swap (scheduled 8 Dec 2026); with it off nothing changes; with it on
every voice is even at its own refit's training-average reading, exactly as the paper mind (engine15/centred_mind.py)
computes it; a fit saved before the mean was kept gets it once. No network.

    py -3 -m pytest -q -p no:cacheprovider tests/test_centred_prior.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import centred_mind as cm, leanprep, model  # noqa: E402
from engine15.config import CFG  # noqa: E402
from test_regime_trust import ASSETS, planted  # noqa: E402

FIT = dict(refit_every=96, train_days=3, train_step=4, min_train_rows=60)


def walk(prep, d, centred):
    cfg = dict(prep["cfg"], centred_prior=centred, **FIT)
    n, b = len(prep["times"]), prep["birth_idx"]
    f = cm._floor(prep, cfg)                                     # the first row a fit may learn from, as prepare_live
    return leanprep.walk_forward_cached(prep["X"], prep["ready"], prep["y"], cfg, b, f, n, str(d))


def test_off_in_the_shipped_code_and_only_for_named_groups():
    assert CFG["centred_prior_groups"] == ("crypto",)           # the owner's swap, 8 Dec 2026 (think15-v5.2.17)
    assert leanprep.centred_for(CFG, "crypto") and not leanprep.centred_for(CFG, "energy")
    assert not leanprep.centred_for(dict(CFG, centred_prior_groups=()), "crypto")
    on = dict(CFG, centred_prior_groups=("crypto",))
    assert leanprep.centred_for(on, "crypto") and not leanprep.centred_for(on, "energy")
    assert leanprep._fit_sig(dict(CFG, centred_prior=True)) == leanprep._fit_sig(dict(CFG, centred_prior=False))


def test_off_changes_nothing(tmp_path):
    prep = planted(n=600, birth=100)
    p0, m0, _ = walk(prep, tmp_path / "a", False)
    p1, m1, _ = walk(dict(prep, cfg=dict(prep["cfg"])), tmp_path / "b", None)
    for a in ASSETS:
        assert np.array_equal(p0[a].arr, p1[a].arr, equal_nan=True)
    for (s0, w0, _), (s1, w1, _) in zip(m0, m1):
        assert s0 == s1 and all(np.array_equal(w0[v], w1[v]) for v in model.VOICES)


def test_on_is_the_paper_minds_centring_refit_by_refit(tmp_path):
    prep = planted(n=600, birth=100)
    cfg = dict(prep["cfg"], **FIT)
    p0, m0, _ = walk(prep, tmp_path / "off", False)
    p1, m1, _ = walk(prep, tmp_path / "on", True)
    full = dict(prep, cfg=cfg)
    n, every = len(prep["times"]), cfg["refit_every"]
    for (s, w_off, _r), (s1, w_on, _r1) in zip(m0, m1):
        assert s == s1
        xbar = cm.training_mean(full, ASSETS, s, cfg)
        for v in model.VOICES:
            cols = model._COLS[v]
            want = cm.centre(w_off[v], xbar[cols]) if cols else w_off[v]
            assert np.allclose(w_on[v], want, atol=1e-12), v
            chunk = slice(s, min(s + every, n))
            for a in ASSETS:
                pr = model.predict(want, np.asarray(prep["X"][a][chunk])[:, cols])
                pr[~prep["ready"][a][chunk]] = np.nan
                got = p1[a].arr[chunk.start - prep["birth_idx"]:chunk.stop - prep["birth_idx"], model.VOICE_NAMES.index(v)]
                assert np.allclose(got, pr, atol=1e-12, equal_nan=True)
    li = model.VOICE_NAMES.index("levels")
    assert any(np.nanmax(np.abs(p1[a].arr[:, li] - p0[a].arr[:, li])) > 0 for a in ASSETS)


def test_a_fit_saved_without_its_mean_gets_it_once_and_the_same_answer(tmp_path):
    prep = planted(n=600, birth=100)
    d = tmp_path / "fits"
    p_ref, _m, _ = walk(prep, tmp_path / "ref", True)
    walk(prep, d, False)                                        # fits on disk
    for f in os.listdir(d):                                     # as an older engine saved them: no mean beside them
        path = os.path.join(d, f)
        with np.load(path) as z:
            keep = dict((k, z[k]) for k in z.files if k != leanprep.XBAR_KEY)
        np.savez(path + ".tmp.npz", **keep)
        os.replace(path + ".tmp.npz", path)
    p2, _m2, rep = walk(prep, d, True)
    assert rep["refits"] == 0 and rep["reused"] > 0             # the fits were reused, not made again
    for a in ASSETS:
        assert np.allclose(p2[a].arr, p_ref[a].arr, atol=1e-12, equal_nan=True)
    for f in os.listdir(d):
        with np.load(os.path.join(d, f)) as z:
            assert leanprep.XBAR_KEY in z.files                 # kept for the next step
