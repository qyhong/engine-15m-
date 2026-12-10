# -*- coding: utf-8 -*-
"""H166: the six FX majors (EURUSD, GBPUSD, AUDUSD, USDCAD, USDCHF, NZDUSD) in history, as ONE new group of their own,
graded by the main book under USDJPY's live rules; USDJPY's own group replayed beside it as the reference (not graded).
Registered in research/HYPOTHESES.md (H166) before any of the six pairs' bars was downloaded. Research only: it changes
no engine file, no config and nothing under data/ (the six pairs' bars are written to this study's own folder).

    py -3 -X utf8 research/h166_fx_majors.py bars     # build the six pairs' 15m history (Dukascopy + Yahoo, extdata rules)
    py -3 -X utf8 research/h166_fx_majors.py run      # the replay and the read-outs (heavy: one job at a time)

Writes research/out/h166_fx_majors/{bars_report.json, results.json, report.md, trades_<PAIR>.csv}.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine15 import backtest, data, extdata, live, livefeeds  # noqa: E402
from engine15.config import CFG, voting_for  # noqa: E402

OUT = os.path.join(ROOT, "research", "out", "h166_fx_majors")
BARS_DIR = os.path.join(OUT, "data")                       # the six pairs' bars: never data/
STORE = os.environ.get("H166_STORE", r"C:\tmp\kronos\data\markets_fx")
PAIRS = ("EURUSD", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD")
YAHOO = {"EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X", "AUDUSD": "AUDUSD=X", "USDCAD": "CAD=X", "USDCHF": "CHF=X",
         "NZDUSD": "NZDUSD=X"}
REF = "USDJPY"
RULES_OF = "USDJPY"                                        # registered: every pair trades under USDJPY's live rules
LAST_YEAR = "2025-11-11"
CONTROLS, SEED = 50, 7
COSTS = (1.5, 2.2)
MAX_MISSING = 0.02                                         # registered: more than 2% weekday sessions missing -> not graded
START = 10000.0


def _patch_markets():
    """The six pairs as FX markets for extdata (in this process only), reading the FX store."""
    for p in PAIRS:
        extdata.MARKETS[p] = {"name": p, "yahoo": YAHOO[p], "session": "fx", "decimals": 5}
    extdata.DUKA_DIR = STORE
    # The sources reload a market's bars through data.load(asset) -> data.path_for (engine15/sources/structure.py),
    # so the six pairs are read from this study's folder there too; every other file stays in data/.
    if not getattr(data.path_for, "_h166", False):
        base = data.path_for

        def path_for(asset):
            if asset in PAIRS and data.DATA_DIR != BARS_DIR:
                return os.path.join(BARS_DIR, "%s_15m.csv" % asset.lower())
            return base(asset)
        path_for._h166 = True
        data.path_for = path_for


def _with_bars_dir(fn):
    """Run fn with data.DATA_DIR pointing at this study's folder (the six pairs live there only)."""
    old = data.DATA_DIR
    data.DATA_DIR = BARS_DIR
    try:
        return fn()
    finally:
        data.DATA_DIR = old


def missing_share(asset, df):
    """Share of the sessions the FX week should have (extdata.open_mask on a full 15m grid) that have no bar."""
    grid = pd.date_range(df.index[0], df.index[-1], freq="15min", tz="UTC")
    want = grid[extdata.open_mask(asset, grid)]
    have = want.isin(df.index)
    return float(1.0 - have.mean()) if len(want) else 1.0


def cmd_bars():
    os.makedirs(BARS_DIR, exist_ok=True)
    _patch_markets()
    rep = {}
    for p in PAIRS:
        def build(p=p):
            r = extdata.build_history(p)
            df = data.load(p)
            r = dict((k, v) for k, v in r.items() if isinstance(v, (int, float, str, bool, type(None))))
            r["missing_share_after_2019"] = round(missing_share(p, df[df.index >= "2019-01-07"]), 5)
            r["first"], r["last"], r["bars"] = str(df.index[0]), str(df.index[-1]), int(len(df))
            return r
        rep[p] = _with_bars_dir(build)
        print(p, rep[p]["bars"], rep[p]["first"], rep[p]["last"], "missing", rep[p]["missing_share_after_2019"],
              "ratio", round(rep[p].get("splice_ratio", float("nan")), 6), flush=True)
    rep["_written_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(os.path.join(OUT, "bars_report.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)


# ------------------------------------------------------------------ the book and its read-outs
def book_cfg(cfg):
    """USDJPY's live main-book rules (cost, leverage cap, Target 1 / Target 2 handling) on this group's cfg."""
    return live.asset_cfg(RULES_OF, cfg)


def run_main(prep, a, lo, hi, odds=None, cost_mult=1.0):
    cfg = prep["cfg"]
    ev = prep["ev"][a]
    acfg = book_cfg(cfg)
    t1_of = t2_of = None
    if acfg.get("be_t1"):
        t1_of = lambda i, side, entry, stop, ev=ev: live.plan_targets(        # noqa: E731
            int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_1")
        if acfg.get("t2_exit"):
            t2_of = lambda i, side, entry, stop, ev=ev: live.plan_targets(    # noqa: E731
                int(side), float(entry), float(stop), ev.iloc[max(i - 1, 0)]).get("target_2")
    return backtest.run_book(prep["px"][a], prep["odds"][a] if odds is None else odds, ev["shock"].values,
                             ev["tide"].values, (cfg["barrier_atr"] * ev["atr1h"]).values, acfg, lo, hi, cost_mult,
                             bias=ev["htf_bias"].values if "htf_bias" in ev else None,
                             guard=ev["release_soon"].values if "release_soon" in ev else None,
                             t1_of=t1_of, t2_of=t2_of)


def fall_pct(eq, base):
    e = np.asarray(eq, dtype=float)
    e = np.concatenate([[float(base)], e[np.isfinite(e)]])
    return float(np.min(e / np.maximum.accumulate(e) - 1.0) * 100.0)


def period(book, times, a, z, lo):
    """Gain %, worst fall %, closed trades (distinct entries; a half closed at Target 1 is not a second trade), rows,
    win rate (by entry, summed pnl) over sessions a .. z-1."""
    eq = book["equity"]
    prev = eq[lo:a][np.isfinite(eq[lo:a])]
    base = float(prev[-1]) if len(prev) else START
    seg = eq[a:z]
    seg = seg[np.isfinite(seg)]
    end = float(seg[-1]) if len(seg) else base
    tr = book["trades"]
    t = tr[(tr.i_in >= a) & (tr.i_in < z) & (tr.why_out != "OPEN")]
    by_entry = t.groupby("i_in").pnl_pct.sum() if len(t) else pd.Series(dtype=float)
    return {"from": str(times[a]) if a < len(times) else None, "to": str(times[z - 1]) if z > a else None,
            "gain_pct": round((end / base - 1.0) * 100.0, 2), "worst_fall_pct": round(fall_pct(seg, base), 2),
            "trades": int(len(by_entry)), "rows": int(len(t)),
            "win_rate_pct": round(float((by_entry > 0).mean() * 100), 1) if len(by_entry) else None}


def grade(p):
    full, h1, h2 = p["periods"]["all"], p["periods"]["h1"], p["periods"]["h2"]
    legs = {"1_gain_above_0": full["gain_pct"] > 0,
            "2_both_halves_above_0": h1["gain_pct"] > 0 and h2["gain_pct"] > 0,
            "3_gain_at_2.2x_costs_above_0": p["gain_at_cost_x"]["2.2"] > 0,
            "4_beats_90pct_of_shifted": p["shifted"]["beats_pct"] >= 90.0}
    return legs, all(legs.values())


def read_group(prep, graded, log):
    times = prep["times"]
    lo = int(prep["birth_idx"])
    hi = len(times)
    mid_t = times[lo] + (times[hi - 1] - times[lo]) / 2
    mid = int(times.searchsorted(mid_t))
    ly = max(int(times.searchsorted(pd.Timestamp(LAST_YEAR, tz="UTC"))), lo)
    out = {}
    for a in prep["assets"]:
        b = run_main(prep, a, lo, hi)
        r = {"periods": {"all": period(b, times, lo, hi, lo), "h1": period(b, times, lo, mid, lo),
                         "h2": period(b, times, mid, hi, lo), "from_" + LAST_YEAR: period(b, times, ly, hi, lo)}}
        r["gain_at_cost_x"] = {}
        for m in COSTS:
            bm = run_main(prep, a, lo, hi, cost_mult=m)
            r["gain_at_cost_x"][str(m)] = period(bm, times, lo, hi, lo)["gain_pct"]
        c, o = prep["px"][a]["close"], prep["px"][a]["open"]
        seg = c[lo:hi] / o[lo]
        r["buy_and_hold"] = {"gain_pct": round(float(seg[-1] - 1) * 100, 2),
                             "worst_fall_pct": round(float((seg / np.maximum.accumulate(seg) - 1).min()) * 100, 2)}
        rng = np.random.RandomState(SEED)
        month = 30 * 96
        draws = []
        for _ in range(CONTROLS):
            k = int(rng.randint(month, max(hi - lo - month, month + 1)))
            od = prep["odds"][a].copy()
            od[lo:hi] = np.roll(od[lo:hi], k, axis=0)
            draws.append(period(run_main(prep, a, lo, hi, odds=od), times, lo, hi, lo)["gain_pct"])
        d = np.array(draws)
        mine = r["periods"]["all"]["gain_pct"]
        r["shifted"] = {"draws": int(len(d)), "median_gain_pct": round(float(np.median(d)), 2),
                        "p95_gain_pct": round(float(np.percentile(d, 95)), 2),
                        "beats_pct": round(float((mine > d).mean() * 100), 1)}
        if graded:
            r["legs"], r["passes"] = grade(r)
        tr = b["trades"].copy()
        tr.insert(0, "time_in", times[tr.i_in.values].astype(str))
        tr.insert(1, "time_out", times[np.minimum(tr.i_out.values, hi - 1)].astype(str))
        tr.to_csv(os.path.join(OUT, "trades_%s.csv" % a), index=False)
        out[a] = r
        log("%s: gain %.2f%%, worst fall %.2f%%, %d trades; halves %.2f / %.2f; x2.2 %.2f; beats %.0f%% of shifted%s"
            % (a, mine, r["periods"]["all"]["worst_fall_pct"], r["periods"]["all"]["trades"],
               r["periods"]["h1"]["gain_pct"], r["periods"]["h2"]["gain_pct"], r["gain_at_cost_x"]["2.2"],
               r["shifted"]["beats_pct"], (" -> PASS" if r.get("passes") else " -> no pass") if graded else " (reference)"))
    return out, {"window": [str(times[lo]), str(times[hi - 1])], "middle": str(times[mid])}


def prepare_group(assets, bars_dir, log):
    def load():
        return dict((a, data.load(a)) for a in assets)
    bars = _with_bars_dir(load) if bars_dir else load()
    end = min(df.index[-1] for df in bars.values())
    bars = dict((a, df[df.index <= end]) for a, df in bars.items())
    funding = dict((a, None) for a in assets)
    lv = dict((a, pd.DataFrame(columns=livefeeds.LIVE_RAW)) for a in assets)   # history has no live reads
    cfg = dict(CFG, assets=tuple(assets), voting=voting_for("fx"))
    t0 = time.time()
    prep = backtest.prepare(cfg=cfg, bars=bars, funding=funding, live=lv, log=log)
    log("prepared %s in %.0f s" % (",".join(assets), time.time() - t0))
    return prep, str(end)


def cmd_run():
    os.makedirs(OUT, exist_ok=True)
    rep_path = os.path.join(OUT, "bars_report.json")
    rep = json.load(open(rep_path, encoding="utf-8"))
    graded = [p for p in PAIRS if p in rep and rep[p]["missing_share_after_2019"] <= MAX_MISSING]
    not_graded = [p for p in PAIRS if p not in graded]
    log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)   # noqa: E731
    res = {"registered": "H166, research/HYPOTHESES.md", "version": CFG["version"], "rules_of": RULES_OF,
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "not_graded": not_graded,
           "bars": dict((p, rep[p]) for p in PAIRS if p in rep)}
    _patch_markets()
    prep, end = prepare_group(graded, True, log)
    res["last_session"] = end
    res["pairs"], res["span"] = read_group(prep, True, log)
    del prep
    ref, _ = prepare_group([REF], False, log)
    res["reference"], res["reference_span"] = read_group(ref, False, log)
    res["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, default=str)
    write_report(res)


def write_report(res):
    L = ["# H166: six FX majors in history (main book, USDJPY's live rules)", "",
         "Engine %s. Window %s to %s (middle %s). Not graded (data): %s." % (
             res["version"], res["span"]["window"][0], res["span"]["window"][1], res["span"]["middle"],
             ", ".join(res["not_graded"]) or "none"), "",
         "| Pair | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats shifted | Hold % | Passes |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    rows = list(res["pairs"].items()) + [(k + " (reference)", v) for k, v in res["reference"].items()]
    for a, r in rows:
        p = r["periods"]
        L.append("| %s | %+.2f | %.2f | %d | %+.2f | %+.2f | %+.2f | %.0f%% | %+.2f | %s |" % (
            a, p["all"]["gain_pct"], p["all"]["worst_fall_pct"], p["all"]["trades"], p["h1"]["gain_pct"],
            p["h2"]["gain_pct"], r["gain_at_cost_x"]["2.2"], r["shifted"]["beats_pct"], r["buy_and_hold"]["gain_pct"],
            ("yes" if r["passes"] else "no") if "passes" in r else "-"))
    L += ["", "History can reject, never prove. Nothing here reaches the page, the signals, the vault or any member."]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "bars":
        cmd_bars()
    elif cmd == "run":
        cmd_run()
    else:
        sys.exit(__doc__)
