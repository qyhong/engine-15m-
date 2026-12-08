# -*- coding: utf-8 -*-
"""old_lead_mind -- H152: the trail Setups rule on BTC and ETH on the OLD Lead, the one before think15-v5.2.17.
A shadow MIND. PAPER ONLY. NOT passed.

Why (research/HYPOTHESES.md H152, 8 Dec 2026). On history the members' BTC longs did better on the centred Lead and
their ETH longs on the old one, but that pairing was picked after seeing the numbers, so history cannot grade it. H152
runs ETH's half forward on paper with its pass rule written first. BTC's half is the live engine.

    the cards     exactly centred_mind's (the live engine's own weekly fits, prep["models"]), EXCEPT the two intercepts:
                  even_prior's level ones, up = down = their mean, the sum (so the "neither" odds) unchanged. Since
                  v5.2.17 prep["models"] holds the crypto fits ALREADY centred (leanprep.walk_forward_cached applies
                  model.centre_intercepts when CFG["centred_prior_groups"] names the group). Centring keeps the sum of
                  the two intercepts, so levelling a centred fit gives back precisely what even_prior left; levelling a
                  fit that was never centred changes nothing. Either way this mind reads the pre-v5.2.17 Lead
                  (tests/test_old_lead_mind.py compares it with leanprep run with the centring off).
    the trust     centred_mind's: the live learner on this mind's own graded calls over the same WINDOW, the live mixing.
    the book      `m_old_lead_trail`: the trail Setups rule ({"trail": True, "early": True}), BTC and ETH, $10,000
                  each; it starts flat at its first live bar, and only setups opened from then on count for H152.

It never reaches the page's Setups, the signals or the vault (setups.BOOK / signals.BOOK / setups_voice name other
books; tests/test_old_lead_mind.py). shadows.advance calls `advance` after every other book, inside a try/except, after
m_centred_trail, whose readings-times-weights it reuses (centred_mind.SHARE: the two minds differ in two intercepts a
card). This module writes only its own book (sst["books"][NAME]) and its start record; it keeps no cache.
The read: research/h152_read.py on data/shadow_state.json. No verdict before 30 closed joined ETH longs here.
"""
import numpy as np

from . import centred_mind

NAME = "m_old_lead_trail"
HYPOTHESIS = "H152"
LABEL = "NOT passed, paper only"
TITLE = ("Old-Lead mind (H152): the trail rule on BTC and ETH with every card even at a zero reading, as before the "
         "centred Lead. NOT passed, paper only")
ASSETS = centred_mind.ASSETS
RULE = dict(centred_mind.RULE)
YARD = centred_mind.YARD


def level(W):
    """One card's fit with even_prior's intercepts: up and down level at their mean (the sum, and every weight, stay).
    The inverse of model.centre_intercepts on a fit even_prior had levelled; idempotent."""
    W = np.array(W, dtype=float, copy=True)
    W[:, 0] = W[:, 0].mean()
    return W


def intercepts(cfg):
    """f(W) -> W for centred_mind.odds. The old Lead is defined by even_prior; without it a centred fit cannot be
    taken back (the raw intercepts are not kept), so the mind refuses rather than trade on something else."""
    if not cfg.get("even_prior"):
        raise ValueError("the old Lead needs even_prior (CFG): the raw intercepts are not kept")
    return level


def odds(prep, assets, n, window=None, share=None):
    """The mind's odds at sessions r0 .. n-1 (centred_mind.odds with the level intercepts). -> (r0, {asset: (n - r0, 3)})"""
    return centred_mind.odds(prep, assets, n, window=centred_mind.WINDOW if window is None else window,
                             intercepts=intercepts(prep["cfg"]), share=share)


def advance(prep, group, assets, lo, n, sst, cfg=None, mains_before=None, log=None):
    """Advance the mind's book on BTC and ETH to session n-1 (changes only sst["books"][NAME] and its start record).
    -> {(NAME, asset): trades}"""
    import sys
    return centred_mind.advance(prep, group, assets, lo, n, sst, cfg=cfg, mains_before=mains_before, log=log,
                                mind=sys.modules[__name__])


def view_extra(st):
    """What the page view of one market's book adds to shadows.asset_view."""
    m = (st or {}).get("mind") or {}
    return {"label": LABEL, "old_lead_pts": m.get("lead_pts")}
