# -*- coding: utf-8 -*-
"""H129 (registered 2 Dec 2026, 11:22 UTC, before this file): a limit entry at the next support / resistance level at least
half a stop away, for setups the VIP members did not join. Research only; changes nothing.

    python research/h129_level_limit.py --fits-dir <folder with crypto/> --out <folder>
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h120_forced_and_cap as h120  # noqa: E402
import h126_bounce_add as h126  # noqa: E402
from engine15 import data, labels, levels, shadows  # noqa: E402

LADDER = 4
BAR = 5.0                                         # the vault's Lead bar
MODES = (("far0.50", 0.5), ("near", 0.0), ("far0.25", 0.25), ("far1.00", 1.0))   # "far0.50" decides


def pick(lad, E, S0, s, min_r):
    """The first ladder level at least min_r x R from E against the trade and strictly inside S0 (None if none)."""
    R = abs(E - S0)
    for L in lad:
        if s * (E - L) >= min_r * R and s * (L - S0) > 0:
            return float(L)
        if s * (L - S0) <= 0:                     # the ladder runs away from the price: past the stop, nothing further
            return None
    return None


def limits(tr, px, odds, lv, cost, min_r):
    """-> one row per setup: the level, whether the limit filled, and its R (0 when unfilled)."""
    o, h, l = px["open"], px["high"], px["low"]
    lead = (odds[:, labels.UP] - odds[:, labels.DOWN]) * 100.0
    sup, res = lv["sup_ladder"].values, lv["res_ladder"].values
    rows = []
    for t in tr.itertuples(index=False):
        s, E, S0, a, z = int(t.side), float(t.p_in), float(t.stop0), int(t.i_in), int(t.i_out)
        R = abs(E - S0)
        if not (R > 0):
            continue
        lad = res[a] if s == -1 else sup[a]
        L = pick(lad if isinstance(lad, tuple) else (), E, S0, s, min_r)
        fill, r = None, 0.0
        if L is not None:
            for k in range(a + 1, z + 1):
                through = (h[k] >= L) if s == -1 else (l[k] <= L)
                if not through:
                    continue
                if k == z and s * (float(t.p_out) - L) > 0:   # exit bar: only if the exit is at or beyond L against the trade
                    break
                beyond = (o[k] >= L) if s == -1 else (o[k] <= L)
                fill = float(o[k]) if beyond else L
                break
        if fill is not None:
            r = (s * (float(t.p_out) - fill) - cost * (fill + float(t.p_out))) / R
        rows.append({"t_in_ms": int(t.t_in_ms), "t_out_ms": int(t.t_out_ms), "side": s, "p_in": E, "stop0": S0,
                     "level": L, "level_r": (s * (E - L) / R) if L is not None else None, "filled": fill is not None,
                     "fill": fill, "p_out": float(t.p_out), "why_out": t.why_out, "lead_dir": float(s * lead[a]),
                     "r_limit": r, "r_setup": float(t.r_mult)})
    return pd.DataFrame(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    h120.CAPS = (("live", 0.40),)
    assert dict(shadows.CHALLENGERS["b_trail_setups"]["rule"]) == h126.RULE
    prep = h120.prep_group("crypto", h126.ASSETS, os.path.join(a.fits_dir, "crypto"), h126.END, log=say)
    times, n = prep["times"], len(prep["times"])
    tms = np.asarray(data.to_ms(times), dtype=np.int64)
    mid_ms, hold_ms = (pd.Timestamp(d, tz="UTC").value // 10 ** 6 for d in (h126.MID, h126.HOLD))
    res = {"end": str(times[-1])[:16], "modes": {}}
    got = dict((k, []) for k, _ in MODES)
    for m in h126.ASSETS:
        ok = np.isfinite(prep["odds"]["live"][m][:, 0])
        lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
        aux = shadows.aux_from_ev(prep["ev"][m], prep["px"][m])
        tgt = aux["targets"]
        row_of = lambda k, tgt=tgt: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float)   # noqa: E731
        inp = shadows.book_inputs(dict(prep, odds=prep["odds"]["live"]), m)
        cfg = shadows.asset_cfg(m, dict(prep["cfg"]))
        b = shadows.run(inp["px"], inp["odds"], inp["shock"], inp["tide"], inp["unit"], cfg, lo, n, bias=inp["bias"],
                        guard=inp["guard"], rule=dict(h126.RULE), aux=aux, times_ms=tms, row_of=row_of)
        tr = b["trades"].copy()
        lv = levels.build(data.load(m).reindex(times), ladder=LADDER)
        say("%s: %d trades, %.1fR; ladder built" % (m, len(tr), tr.r_mult.sum()))
        for key, mr in MODES:
            d = limits(tr, inp["px"], np.asarray(inp["odds"]), lv, cfg["cost_side"], mr)
            d["coin"] = m
            d.to_csv(os.path.join(a.out, "limits_%s_%s.csv" % (m, key)), index=False)
            got[key].append(d)

    def part(x):
        out = {}
        for k, sel in (("all", np.ones(len(x), bool)), ("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms),
                       ("holdout", x.t_in_ms >= hold_ms), ("BTC", x.coin == "BTCUSDT"), ("ETH", x.coin == "ETHUSDT")):
            y = x[sel]
            f = y[y.filled]
            out[k] = {"setups": int(len(y)), "with_level": int(y.level.notna().sum()), "filled": int(len(f)),
                      "fill_pct_of_levels": float(len(f) / max(1, y.level.notna().sum()) * 100),
                      "sum_r": float(f.r_limit.sum()), "mean_r_per_fill": float(f.r_limit.mean()) if len(f) else None,
                      "won_pct": float((f.r_limit > 0).mean() * 100) if len(f) else None,
                      "setups_own_sum_r": float(y.r_setup.sum()),
                      "median_level_r": float(y.level_r.median()) if y.level.notna().any() else None}
        return out
    for key, _ in MODES:
        A = pd.concat(got[key], ignore_index=True)
        res["modes"][key] = {"below_bar": part(A[A.lead_dir < BAR]), "all_setups": part(A),
                             "lead_4_to_5": part(A[(A.lead_dir >= 4.0) & (A.lead_dir < BAR)])}
    c = res["modes"]["far0.50"]["below_bar"]
    chk = {"h1_above_0": c["h1"]["sum_r"] > 0, "h2_above_0": c["h2"]["sum_r"] > 0}
    res["bar"] = dict((k, bool(v)) for k, v in chk.items())
    res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    for key, _ in MODES:
        for sub in ("below_bar", "all_setups", "lead_4_to_5"):
            x = res["modes"][key][sub]
            say("%s %s: %s" % (key, sub, " | ".join(
                "%s %d set, %d lvl, %d fill (%.0f%%), %.1fR, mean %s, setups %.1fR" % (
                    k, v["setups"], v["with_level"], v["filled"], v["fill_pct_of_levels"], v["sum_r"],
                    "%.3f" % v["mean_r_per_fill"] if v["mean_r_per_fill"] is not None else "-", v["setups_own_sum_r"])
                for k, v in x.items())))
    say("median level distance (far0.50, below bar): %s R" % c["all"]["median_level_r"])
    say("%s %s" % (res["verdict"], res["bar"]))


if __name__ == "__main__":
    main()
