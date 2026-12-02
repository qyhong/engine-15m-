# -*- coding: utf-8 -*-
"""H130 (registered 2 Dec 2026, 22:27 UTC, before this file): gold and silver for the VIP members. The trail Setups rule on
XAUUSD and XAGUSD through the engine's own shadows.run (odds as leanprep builds them, from a COPY of the cached fits),
joined only above the Lead bar; BTC and ETH run beside them for the members' idle time. Research only; changes nothing.

    python research/h130_metals_members.py --fits-dir <folder with crypto/ and metals/> --out <folder>
"""
import argparse
import gc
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
from engine15 import data, labels, shadows  # noqa: E402

TRAIL = {"trail": True, "early": True}
TARGETS = {"targets": True, "early": True}
GROUPS = (("crypto", ["BTCUSDT", "ETHUSDT"]), ("metals", ["XAUUSD", "XAGUSD"]))
METALS = ("XAUUSD", "XAGUSD")
CRYPTO_BARS = {"BTCUSDT": 5.0, "ETHUSDT": 3.0}    # the vault's bars on 2 Dec 2026
METAL_BAR = 5.0                                   # decides; 3.0 and "every setup" are described only
COST_HI = 0.0010                                  # check 3: BTC's cost a side
DAY_MS = 86400 * 1000
YEAR_MS = 365.25 * DAY_MS


def book(prep, m, rule, tms, n):
    """-> the rule's trades on market m, with the opening Lead at the deciding close (lead_dir) and one bar later."""
    ok = np.isfinite(prep["odds"]["live"][m][:, 0])
    lo = max(int(np.argmax(ok)) if ok.any() else n, prep["birth_idx"], 1)
    aux = shadows.aux_from_ev(prep["ev"][m], prep["px"][m])
    tgt = aux["targets"]
    row_of = lambda k, tgt=tgt: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float)   # noqa: E731
    inp = shadows.book_inputs(dict(prep, odds=prep["odds"]["live"]), m)
    cfg = shadows.asset_cfg(m, dict(prep["cfg"]))
    b = shadows.run(inp["px"], inp["odds"], inp["shock"], inp["tide"], inp["unit"], cfg, lo, n, bias=inp["bias"],
                    guard=inp["guard"], rule=dict(rule), aux=aux, times_ms=tms, row_of=row_of)
    tr = b["trades"].copy()
    odds = np.asarray(inp["odds"])
    lead = (odds[:, labels.UP] - odds[:, labels.DOWN]) * 100.0
    delay = int(cfg.get("fill_delay_bars", 0) or 0)
    k = tr.i_in.values.astype(int) - 1 - delay           # the close that decided the entry
    k1 = np.minimum(tr.i_in.values.astype(int), n - 1)    # H129's bar (one after an early entry's deciding close)
    tr["coin"] = m
    tr["lead_dir"] = tr.side.values * lead[k]
    tr["lead_h129"] = tr.side.values * lead[k1]
    tr["cost_side"] = float(cfg["cost_side"])
    R = (tr.p_in - tr.stop0).abs()
    extra = (COST_HI - tr.cost_side) * (tr.p_in + tr.p_out) * tr.qty / tr.risk_usd
    tr["r_hi"] = np.where(R > 0, tr.r_mult - extra, np.nan)
    return tr, int(tms[lo]), delay


def merged(iv):
    """Sorted, merged [start, end] intervals."""
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def idle(tr, start_ms, end_ms):
    """The members' idle time for the joined setups in tr, over [start_ms, end_ms]."""
    x = tr[(tr.t_in_ms >= start_ms) & (tr.t_in_ms <= end_ms)]
    iv = merged([(int(a), int(min(b, end_ms))) for a, b in zip(x.t_in_ms, x.t_out_ms)])
    span = end_ms - start_ms
    held = sum(b - a for a, b in iv)
    gaps = np.array([iv[i + 1][0] - iv[i][1] for i in range(len(iv) - 1)], dtype=float)
    yrs = span / YEAR_MS
    return {"setups": int(len(x)), "setups_per_year": float(len(x) / yrs), "flat_pct": float(100 - held / span * 100),
            "gaps_30h_per_year": float((gaps > 30 * 3600e3).sum() / yrs),
            "gaps_3d_per_year": float((gaps > 3 * DAY_MS).sum() / yrs),
            "gaps_7d_per_year": float((gaps > 7 * DAY_MS).sum() / yrs),
            "longest_gap_days": float(gaps.max() / DAY_MS) if len(gaps) else None}


def joined(tr, bars, col="lead_dir"):
    """The setups a member joins: opening Lead at least the coin's bar (None: every setup)."""
    keep = np.zeros(len(tr), bool)
    for m, bar in bars.items():
        sel = (tr.coin == m).values
        keep |= sel if bar is None else sel & (tr[col].values >= bar)
    return tr[keep]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fits-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    say = lambda s: print(s, flush=True)                                  # noqa: E731
    h120.CAPS = (("live", 0.40),)
    assert dict(shadows.CHALLENGERS["b_trail_setups"]["rule"]) == TRAIL
    assert dict(shadows.CHALLENGERS["b_targets"]["rule"]) == TARGETS
    mid_ms, hold_ms = (pd.Timestamp(d, tz="UTC").value // 10 ** 6 for d in (h126.MID, h126.HOLD))
    end_ms = pd.Timestamp(h126.END, tz="UTC").value // 10 ** 6
    trades = {"trail": [], "targets": []}
    starts, delays = {}, {}
    for g, assets in GROUPS:
        prep = h120.prep_group(g, assets, os.path.join(a.fits_dir, g), h126.END, log=say)
        n = len(prep["times"])
        tms = np.asarray(data.to_ms(prep["times"]), dtype=np.int64)
        for m in assets:
            for key, rule in (("trail", TRAIL), ("targets", TARGETS)):
                if key == "targets" and m not in METALS:
                    continue
                tr, starts[m], delays[m] = book(prep, m, rule, tms, n)
                tr.to_csv(os.path.join(a.out, "trades_%s_%s.csv" % (key, m)), index=False)
                trades[key].append(tr)
                say("%s %s: %d setups, %.1fR, fill delay %d, from %s" % (
                    key, m, len(tr), tr.r_mult.sum(), delays[m], str(pd.Timestamp(starts[m], unit="ms"))[:16]))
        del prep
        gc.collect()
    T = pd.concat(trades["trail"], ignore_index=True)
    G = pd.concat(trades["targets"], ignore_index=True)
    start_ms = max(starts.values())                     # the span every market has readings for

    def part(x, col="r_mult"):
        out = {}
        for k, sel in (("all", np.ones(len(x), bool)), ("h1", x.t_in_ms < mid_ms), ("h2", x.t_in_ms >= mid_ms),
                       ("holdout", x.t_in_ms >= hold_ms)) + tuple((m[:3], x.coin == m) for m in sorted(set(x.coin))):
            y = x[sel]
            out[k] = {"n": int(len(y)), "sum_r": float(y[col].sum()),
                      "mean_r": float(y[col].mean()) if len(y) else None,
                      "won_pct": float((y[col] > 0).mean() * 100) if len(y) else None}
        out["worst_fall_r"] = h126.fall_r(x.t_out_ms.values, x[col].values)
        yrs = (end_ms - max(start_ms, int(x.t_in_ms.min()) if len(x) else start_ms)) / YEAR_MS
        out["per_year"] = {"n": float(len(x) / yrs), "sum_r": float(x[col].sum() / yrs)} if yrs > 0 else None
        return out

    met_T = T[T.coin.isin(METALS)]
    cry_T = T[~T.coin.isin(METALS)]
    res = {"end": h126.END, "start_common": str(pd.Timestamp(start_ms, unit="ms"))[:16],
           "starts": dict((m, str(pd.Timestamp(v, unit="ms"))[:16]) for m, v in starts.items()), "fill_delay": delays}
    mbars = {"5.0": 5.0, "3.0": 3.0, "every": None}
    res["metals"] = {}
    for key, bar in mbars.items():
        j = joined(met_T, dict((m, bar) for m in METALS))
        res["metals"][key] = {"cost_engine": part(j), "cost_0.10pct": part(j, "r_hi")}
    res["metals_targets_rule"] = dict((key, part(joined(G, dict((m, bar) for m in METALS)))) for key, bar in mbars.items())
    cj = joined(cry_T, CRYPTO_BARS)
    res["crypto_joined_now"] = part(cj)
    res["crypto_all"] = part(cry_T)
    res["crypto_lead_buckets"] = {}
    for lab, lo_, hi_ in (("below0", -1e9, 0.0), ("0to3", 0.0, 3.0), ("3to5", 3.0, 5.0), ("5up", 5.0, 1e9)):
        res["crypto_lead_buckets"][lab] = part(cry_T[(cry_T.lead_dir >= lo_) & (cry_T.lead_dir < hi_)])
    res["idle"] = {}
    for key, bar in mbars.items():
        both = pd.concat([cj, joined(met_T, dict((m, bar) for m in METALS))], ignore_index=True)
        res["idle"]["with_metals_" + key] = idle(both, start_ms, end_ms)
        res["combined_" + key] = part(both)
    res["idle"]["crypto_now_common_span"] = idle(cj, start_ms, end_ms)
    cstart = max(starts[m] for m in CRYPTO_BARS)
    res["idle"]["crypto_now_own_span"] = idle(cj, cstart, end_ms)
    res["idle"]["crypto_now_own_span_h129_lead"] = idle(joined(cry_T, CRYPTO_BARS, "lead_h129"), cstart, end_ms)
    res["idle"]["crypto_both5_own_span"] = idle(joined(cry_T, {"BTCUSDT": 5.0, "ETHUSDT": 5.0}), cstart, end_ms)
    res["idle"]["crypto_both5_own_span_h129_lead"] = idle(
        joined(cry_T, {"BTCUSDT": 5.0, "ETHUSDT": 5.0}, "lead_h129"), cstart, end_ms)
    c = res["metals"]["5.0"]
    chk = {"h1_above_0": c["cost_engine"]["h1"]["sum_r"] > 0, "h2_above_0": c["cost_engine"]["h2"]["sum_r"] > 0,
           "all_above_0_at_0.10pct": c["cost_0.10pct"]["all"]["sum_r"] > 0}
    res["bar"] = dict((k, bool(v)) for k, v in chk.items())
    res["verdict"] = "survives" if all(chk.values()) else "not shown to help"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)

    def line(p):
        return " | ".join("%s %d %.1fR" % (k, p[k]["n"], p[k]["sum_r"]) for k in p if isinstance(p[k], dict)
                          and "n" in p[k] and "sum_r" in p[k] and k != "per_year") + " | fall %.1fR | %.0f/yr %.1fR/yr" % (
            p["worst_fall_r"], p["per_year"]["n"], p["per_year"]["sum_r"])
    say("start of the common span: %s" % res["start_common"])
    for key in mbars:
        say("metals trail bar %s: %s" % (key, line(res["metals"][key]["cost_engine"])))
        say("   at 0.10%% a side: %s" % line(res["metals"][key]["cost_0.10pct"]))
        say("metals targets bar %s: %s" % (key, line(res["metals_targets_rule"][key])))
    say("crypto joined now (BTC 5.0, ETH 3.0): %s" % line(res["crypto_joined_now"]))
    say("crypto every setup: %s" % line(res["crypto_all"]))
    for lab, p in res["crypto_lead_buckets"].items():
        say("crypto Lead %s: %s" % (lab, line(p)))
    for key in mbars:
        say("combined with metals %s: %s" % (key, line(res["combined_" + key])))
    for key, v in res["idle"].items():
        say("idle %s: %s" % (key, json.dumps(dict((k, round(x, 2) if isinstance(x, float) else x) for k, x in v.items()))))
    say("%s %s" % (res["verdict"], res["bar"]))


if __name__ == "__main__":
    main()
