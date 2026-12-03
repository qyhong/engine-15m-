# -*- coding: utf-8 -*-
"""H134 (registered 3 Dec 2026, 09:12 UTC, before this file): H133's centred cards on BTC only, judged on long setups
(the VIP members are long only since 3 Dec). Same fits, same trust learner (both coins' calls together); only BTC's calls
use the centred intercepts. Research only; reads a COPY of the cached fits.

    python research/h134_btc_only_longs.py --fits-dir <folder with crypto/> --out <folder>
"""
import argparse
import gc
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h126_bounce_add as h126  # noqa: E402
import h130_metals_members as h130  # noqa: E402
import h133_centred_prior as h133  # noqa: E402
from engine15 import data, leanprep, model  # noqa: E402

ASSETS = ["BTCUSDT", "ETHUSDT"]
BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}
VARIANTS = (("live", ()), ("btc_only", ("BTCUSDT",)), ("both", ("BTCUSDT", "ETHUSDT")))


def probs_for(G, models, only):
    """Every voice's calls; the assets in `only` with the centred intercepts, the others with the live ones."""
    cfg, n, b0 = G["cfg"], G["n"], G["birth_idx"]
    H, every, span, step = cfg["horizon"], cfg["refit_every"], cfg["train_days"] * 96, cfg["train_step"]
    V = len(model.VOICES)
    probs = dict((a, np.full((n - b0, V, 3), np.nan)) for a in ASSETS)
    for s, fitted, _rows in models:
        xbar = None
        if only:
            rows = np.arange(max(G["floor"], s - H - span + 1), s - H + 1, step)
            tot, cnt = None, 0
            for a in ASSETS:
                sel = rows[G["ready"][a][rows] & (G["y"][a][rows] >= 0)]
                if len(sel):
                    xs = np.asarray(G["X"][a][sel], dtype=float).sum(axis=0)
                    tot = xs if tot is None else tot + xs
                    cnt += len(sel)
            xbar = tot / cnt
        chunk = slice(s, min(s + every, n))
        for vi, v in enumerate(model.VOICES):
            cols = model._COLS[v]
            Wc = model.centre_intercepts(fitted[v], xbar[cols]) if (only and cols) else fitted[v]
            for a in ASSETS:
                W = Wc if a in only else fitted[v]
                pr = model.predict(W, np.asarray(G["X"][a][chunk])[:, cols])
                pr[~G["ready"][a][chunk]] = np.nan
                probs[a][chunk.start - b0:chunk.stop - b0, vi] = pr
    return dict((a, leanprep.Tail(p, b0, n)) for a, p in probs.items())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    mid_ms, hold_ms = (pd.Timestamp(d, tz="UTC").value // 10 ** 6 for d in (h126.MID, h126.HOLD))
    t0 = time.time()
    G = h133.load_group("crypto", ASSETS, h126.END)
    n = G["n"]
    tms = np.asarray(data.to_ms(G["times"]), dtype=np.int64)
    probs, models, frep = leanprep.walk_forward_cached(G["X"], G["ready"], G["y"], G["cfg"], G["birth_idx"], G["floor"],
                                                       n, os.path.join(a.fits_dir, "crypto"))
    del probs
    gc.collect()
    say("crypto: %d sessions; %d refits, %d from the cache (%.0fs)" % (n, frep["refits"], frep["reused"], time.time() - t0))
    P = {"cfg": G["cfg"], "assets": ASSETS, "times": G["times"], "ev": G["ev"], "px": G["px"], "y": G["y"],
         "res": G["res"], "birth_idx": G["birth_idx"]}
    yrs = (pd.Timestamp(h126.END, tz="UTC") - pd.Timestamp("2020-02-05", tz="UTC")).days / 365.25
    res = {"end": h126.END, "bars": BARS, "variants": {}}
    for name, only in VARIANTS:
        pr = probs_for(G, models, only)
        odds, stats = h133.odds_of(G, pr)
        del pr
        gc.collect()
        frames = []
        for m in ASSETS:
            tr, _s, _d = h130.book(dict(P, odds={"live": odds}), m, h130.TRAIL, tms, n)
            tr.to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (name, m)), index=False)
            frames.append(tr)
        T = pd.concat(frames, ignore_index=True)
        J = h130.joined(T, BARS)
        cell = {"longs": h133.part(J[J.side == 1], mid_ms, hold_ms), "shorts": h133.part(J[J.side == -1], mid_ms, hold_ms),
                "both_sides": h133.part(J, mid_ms, hold_ms), "long_joins_per_year": float((J.side == 1).sum() / yrs),
                "stats": stats}
        res["variants"][name] = cell
        L = cell["longs"]
        say("%-8s LONGS: all %d %+.1fR | h1 %+.1fR | h2 %+.1fR | holdout %+.1fR (%d) | BTC %+.1fR (h1 %+.1f h2 %+.1f) | "
            "ETH %+.1fR | %.0f/yr | shorts %+.1fR | both sides %+.1fR" % (
                name, L["all"]["n"], L["all"]["sum_r"], L["h1"]["sum_r"], L["h2"]["sum_r"], L["holdout"]["sum_r"],
                L["holdout"]["n"], L["BTCUSDT"]["sum_r"], L["BTCUSDT_h1"]["sum_r"], L["BTCUSDT_h2"]["sum_r"],
                L["ETHUSDT"]["sum_r"], cell["long_joins_per_year"], cell["shorts"]["all"]["sum_r"],
                cell["both_sides"]["all"]["sum_r"]))
        json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    Lv, Lb = res["variants"]["live"]["longs"], res["variants"]["btc_only"]["longs"]
    chk = {"h1_above_live": Lb["h1"]["sum_r"] > Lv["h1"]["sum_r"], "h2_above_live": Lb["h2"]["sum_r"] > Lv["h2"]["sum_r"],
           "btc_h1_above_live": Lb["BTCUSDT_h1"]["sum_r"] > Lv["BTCUSDT_h1"]["sum_r"],
           "btc_h2_above_live": Lb["BTCUSDT_h2"]["sum_r"] > Lv["BTCUSDT_h2"]["sum_r"]}
    res["bar"] = dict((k, bool(x)) for k, x in chk.items())
    res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
    res["done"] = True
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    say("VERDICT %s %s" % (res["verdict"], res["bar"]))
    say("done")


if __name__ == "__main__":
    main()
