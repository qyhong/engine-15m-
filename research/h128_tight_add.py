# -*- coding: utf-8 -*-
"""H128 (registered 2 Dec 2026, 09:31 UTC, before this file): half a unit added after the bounce TURNS, as H127, but the add
has its own tight stop just beyond the bounce extreme (size capped at the first unit's quantity). Research only; changes
nothing.

    python research/h128_tight_add.py --fits-dir <folder with crypto/> --out <folder>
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
from engine15 import data, exits, labels, shadows  # noqa: E402

SETTINGS = ((0.5, 0.25, 0.10), (0.5, 0.25, 0.0), (0.5, 0.25, 0.25), (0.5, 0.40, 0.10))   # (bounce, turn, buffer) in R
KEY = lambda b, t, f: "b%.2f_t%.2f_f%.2f" % (b, t, f)                                     # noqa: E731


def adds(tr, px, odds, cost, bounce, turn, buf, arm_r=exits.TRAIL_ARM_R):
    """-> a frame of adds (one per trade at most), as H128 registers them."""
    o, h, l, c = (px[k] for k in ("open", "high", "low", "close"))
    lead = (odds[:, labels.UP] - odds[:, labels.DOWN]) * 100.0
    rows = []
    for t in tr.itertuples(index=False):
        s, E, S0, a, z = int(t.side), float(t.p_in), float(t.stop0), int(t.i_in), int(t.i_out)
        R = abs(E - S0)
        if not (R > 0) or not np.isfinite(t.risk_usd) or t.risk_usd <= 0:
            continue
        best, X = -np.inf, None
        for j in range(a, z):                    # closes of the open trade; the fill is at j+1 <= z
            best = max(best, s * ((h[j] if s == 1 else l[j]) - E))
            if best >= arm_r * R:
                break                            # armed: no add from here on
            adv = l[j] if s == 1 else h[j]       # this bar's most adverse price
            X = adv if X is None else (min(X, adv) if s == 1 else max(X, adv))
            if s * (E - X) >= bounce * R and s * (c[j] - X) >= turn * R and np.sign(lead[j]) == s:
                f = o[j + 1]
                if s * (f - S0) <= 0:            # the open is at or beyond the original stop: nothing to add
                    break
                SA = X - s * buf * R             # beyond the extreme, against the trade
                if s * (SA - S0) < 0:            # never beyond the original stop
                    SA = S0
                if s * (f - SA) <= 0:            # the open is already at or beyond the add's stop
                    break
                q_cap = t.risk_usd / R
                q = 0.5 * t.risk_usd / abs(f - SA)
                capped = q > q_cap
                q = min(q, q_cap)
                out, why = float(t.p_out), "TRADE"
                for k in range(j + 1, z + 1):
                    hit = (l[k] <= SA) if s == 1 else (h[k] >= SA)
                    if hit:
                        gap = (o[k] <= SA) if s == 1 else (o[k] >= SA)
                        out, why = (float(o[k]) if gap else float(SA)), "OWN_STOP"
                        break
                pnl = q * s * (out - f) - cost * q * (f + out)
                rows.append({"t_in_ms": int(t.t_in_ms), "t_out_ms": int(t.t_out_ms), "i_add": j + 1, "side": s, "fill": f,
                             "extreme": float(X), "add_stop": float(SA), "q_ratio": float(q / q_cap), "capped": bool(capped),
                             "out": out, "why_add": why, "why_out": t.why_out, "lead": float(lead[j]),
                             "r_add": pnl / t.risk_usd, "r_base": float(t.r_mult)})
                break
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
    res = {"end": str(times[-1])[:16], "settings": {}}
    base_all, add_all = [], dict((KEY(*g), []) for g in SETTINGS)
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
        tr["coin"] = m
        base_all.append(tr)
        for g in SETTINGS:
            d = adds(tr, inp["px"], np.asarray(inp["odds"]), cfg["cost_side"], *g)
            d["coin"] = m
            d.to_csv(os.path.join(a.out, "adds_%s_%s.csv" % (m, KEY(*g))), index=False)
            add_all[KEY(*g)].append(d)
        say("%s: %d trades, %.1fR" % (m, len(tr), tr.r_mult.sum()))
    B = pd.concat(base_all, ignore_index=True)

    def part(x, col):
        out = {}
        for k, sel in (("all", np.ones(len(x), bool)), ("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms),
                       ("holdout", x.t_in_ms >= hold_ms), ("BTC", x.coin == "BTCUSDT"), ("ETH", x.coin == "ETHUSDT")):
            y = x[sel]
            out[k] = {"n": int(len(y)), "sum_r": float(y[col].sum()), "mean_r": float(y[col].mean()) if len(y) else None,
                      "won": float((y[col] > 0).mean() * 100) if len(y) else None}
        return out
    res["base"] = part(B, "r_mult")
    res["base"]["worst_fall_r"] = h126.fall_r(B.t_out_ms.values, B.r_mult.values)
    for g in SETTINGS:
        A = pd.concat(add_all[KEY(*g)], ignore_index=True)
        cell = part(A, "r_add")
        cell["by_add_exit"] = dict((str(k), [int(v.size), float(v.sum())]) for k, v in A.groupby("why_add").r_add)
        cell["by_trade_exit"] = dict((str(k), [int(v.size), float(v.sum())]) for k, v in A.groupby("why_out").r_add)
        cell["capped"] = int(A.capped.sum())
        cell["combined_worst_fall_r"] = h126.fall_r(np.concatenate([B.t_out_ms.values, A.t_out_ms.values]),
                                                    np.concatenate([B.r_mult.values, A.r_add.values]))
        cell["trades_with_add_pct"] = float(len(A) / len(B) * 100)
        res["settings"][KEY(*g)] = cell
    c = res["settings"][KEY(*SETTINGS[0])]
    chk = {"h1_above_0": c["h1"]["sum_r"] > 0, "h2_above_0": c["h2"]["sum_r"] > 0,
           "fall_within_1.5x": c["combined_worst_fall_r"] >= 1.5 * res["base"]["worst_fall_r"]}
    res["bar"] = dict((k, bool(v)) for k, v in chk.items())
    res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    say("base %s fall %.1fR" % (json.dumps(res["base"]["all"]), res["base"]["worst_fall_r"]))
    for g in SETTINGS:
        x = res["settings"][KEY(*g)]
        say("%s: adds %d (%.0f%% of trades), mean %.3fR, won %.0f%%, capped %d | %s | combined fall %.1fR | add exits %s"
            " | trade exits %s" % (
                KEY(*g), x["all"]["n"], x["trades_with_add_pct"], x["all"]["mean_r"] or 0, x["all"]["won"] or 0, x["capped"],
                " ".join("%s %d %.1fR" % (k, x[k]["n"], x[k]["sum_r"]) for k in ("all", "h1", "h2", "holdout", "BTC", "ETH")),
                x["combined_worst_fall_r"],
                json.dumps(dict((k, [v[0], round(v[1], 1)]) for k, v in x["by_add_exit"].items())),
                json.dumps(dict((k, [v[0], round(v[1], 1)]) for k, v in x["by_trade_exit"].items()))))
    say("%s %s" % (res["verdict"], res["bar"]))


if __name__ == "__main__":
    main()
