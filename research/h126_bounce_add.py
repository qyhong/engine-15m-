# -*- coding: utf-8 -*-
"""H126 (registered 2 Dec 2026, 05:24 UTC, before this file): half a unit added on a bounce while a trail setup is open.
Research only: the trail Setups book on BTC and ETH (the engine's own shadows.run, odds as leanprep builds them, from a COPY of
the cached fits), then one add per trade overlaid as registered. Changes nothing.

    python research/h126_bounce_add.py --fits-dir <folder with crypto/> --out <folder>
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h120_forced_and_cap as h120  # noqa: E402
from engine15 import data, exits, labels, shadows  # noqa: E402

END = "2026-11-30 23:45"
RULE = {"trail": True, "early": True}
ASSETS = ["BTCUSDT", "ETHUSDT"]
MID, HOLD = "2023-06-08", "2025-11-11"
TRIGGERS = (0.5, 0.25, 0.75)                     # 0.5 decides; the other two are described only


def adds(tr, px, odds, cost, trig, arm_r=exits.TRAIL_ARM_R):
    """-> a frame of adds (one per trade at most), as H126 registers them."""
    o, h, l, c = (px[k] for k in ("open", "high", "low", "close"))
    lead = (odds[:, labels.UP] - odds[:, labels.DOWN]) * 100.0
    rows = []
    for t in tr.itertuples(index=False):
        s, E, S0, a, z = int(t.side), float(t.p_in), float(t.stop0), int(t.i_in), int(t.i_out)
        R = abs(E - S0)
        if not (R > 0) or not np.isfinite(t.risk_usd) or t.risk_usd <= 0:
            continue
        best = -np.inf
        for j in range(a, z):                    # closes of the open trade; the fill is at j+1 <= z
            best = max(best, s * ((h[j] if s == 1 else l[j]) - E))
            if best >= arm_r * R:
                break                            # armed: no add from here on
            if s * (c[j] - E) <= -trig * R and np.sign(lead[j]) == s:
                f = o[j + 1]
                if s * (f - S0) <= 0:            # the open is at or beyond the stop: nothing to add
                    break
                q = 0.5 * t.risk_usd / abs(f - S0)
                pnl = q * s * (t.p_out - f) - cost * q * (f + t.p_out)
                rows.append({"t_in_ms": int(t.t_in_ms), "t_out_ms": int(t.t_out_ms), "i_add": j + 1, "side": s, "fill": f,
                             "p_out": float(t.p_out), "why_out": t.why_out, "lead": float(lead[j]),
                             "r_add": pnl / t.risk_usd, "r_base": float(t.r_mult)})
                break
    return pd.DataFrame(rows)


def fall_r(times, r):
    """The worst fall of the summed R in exit order (R, negative)."""
    if not len(r):
        return 0.0
    cum = np.cumsum(np.asarray(r, float)[np.argsort(np.asarray(times), kind="stable")])
    cum = np.concatenate([[0.0], cum])
    return float(np.min(cum - np.maximum.accumulate(cum)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    h120.CAPS = (("live", 0.40),)
    assert dict(shadows.CHALLENGERS["b_trail_setups"]["rule"]) == RULE
    prep = h120.prep_group("crypto", ASSETS, os.path.join(a.fits_dir, "crypto"), END, log=say)
    times, n = prep["times"], len(prep["times"])
    tms = np.asarray(data.to_ms(times), dtype=np.int64)
    mid_ms, hold_ms = (pd.Timestamp(d, tz="UTC").value // 10 ** 6 for d in (MID, HOLD))
    res = {"end": str(times[-1])[:16], "markets": {}, "triggers": {}}
    base_all, add_all = [], dict((g, []) for g in TRIGGERS)
    for m in ASSETS:
        ok = np.isfinite(prep["odds"]["live"][m][:, 0])
        lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
        aux = shadows.aux_from_ev(prep["ev"][m], prep["px"][m])
        tgt = aux["targets"]
        row_of = lambda k, tgt=tgt: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float)   # noqa: E731
        inp = shadows.book_inputs(dict(prep, odds=prep["odds"]["live"]), m)
        cfg = shadows.asset_cfg(m, dict(prep["cfg"]))
        b = shadows.run(inp["px"], inp["odds"], inp["shock"], inp["tide"], inp["unit"], cfg, lo, n, bias=inp["bias"],
                        guard=inp["guard"], rule=dict(RULE), aux=aux, times_ms=tms, row_of=row_of)
        tr = b["trades"].copy()
        tr["coin"] = m
        tr.to_csv(os.path.join(a.out, "trades_%s.csv" % m), index=False)
        base_all.append(tr)
        for g in TRIGGERS:
            d = adds(tr, inp["px"], np.asarray(inp["odds"]), cfg["cost_side"], g)
            d["coin"] = m
            d.to_csv(os.path.join(a.out, "adds_%s_%s.csv" % (m, g)), index=False)
            add_all[g].append(d)
        say("%s: %d trades, %.1fR" % (m, len(tr), tr.r_mult.sum()))
    B = pd.concat(base_all, ignore_index=True)

    def part(x, col, tcol="t_in_ms"):
        out = {}
        for k, sel in (("all", np.ones(len(x), bool)), ("h1", x[tcol] < mid_ms), ("h2", x[tcol] >= mid_ms),
                       ("holdout", x[tcol] >= hold_ms), ("BTC", x.coin == "BTCUSDT"), ("ETH", x.coin == "ETHUSDT")):
            y = x[sel]
            out[k] = {"n": int(len(y)), "sum_r": float(y[col].sum()), "mean_r": float(y[col].mean()) if len(y) else None,
                      "won": float((y[col] > 0).mean() * 100) if len(y) else None}
        return out
    res["base"] = part(B, "r_mult")
    res["base"]["worst_fall_r"] = fall_r(B.t_out_ms.values, B.r_mult.values)
    for g in TRIGGERS:
        A = pd.concat(add_all[g], ignore_index=True)
        cell = part(A, "r_add")
        cell["lead5"] = part(A[np.abs(A.lead) >= 5.0], "r_add")["all"]
        cell["by_exit"] = dict((str(k), [int(v.size), float(v.sum())]) for k, v in A.groupby("why_out").r_add)
        cell["combined_worst_fall_r"] = fall_r(np.concatenate([B.t_out_ms.values, A.t_out_ms.values]),
                                               np.concatenate([B.r_mult.values, A.r_add.values]))
        cell["trades_with_add_pct"] = float(len(A) / len(B) * 100)
        res["triggers"][str(g)] = cell
    c = res["triggers"]["0.5"]
    chk = {"h1_above_0": c["h1"]["sum_r"] > 0, "h2_above_0": c["h2"]["sum_r"] > 0,
           "fall_within_1.5x": c["combined_worst_fall_r"] >= 1.5 * res["base"]["worst_fall_r"]}
    res["bar"] = dict((k, bool(v)) for k, v in chk.items())
    res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    say("base %s fall %.1fR" % (json.dumps(res["base"]["all"]), res["base"]["worst_fall_r"]))
    for g in TRIGGERS:
        x = res["triggers"][str(g)]
        say("trigger %.2fR: adds %d (%.0f%% of trades) | %s | combined fall %.1fR" % (
            g, x["all"]["n"], x["trades_with_add_pct"],
            " ".join("%s %d %.1fR" % (k, x[k]["n"], x[k]["sum_r"]) for k in ("all", "h1", "h2", "holdout", "BTC", "ETH")),
            x["combined_worst_fall_r"]))
    say("%s %s" % (res["verdict"], res["bar"]))


if __name__ == "__main__":
    main()
