# -*- coding: utf-8 -*-
"""H169: the top forward books b_trail, b_targets, b_ema20_1h_t1, b_sma20_1h_t1 on the six FX majors, history.
Registered in research/HYPOTHESES.md (H169) before any number was computed. Same bars, group, window, costs and
read-outs as H166 (research/h166_fx_majors.py, whose helpers this file reuses); only the book differs: each book is
shadows.run with its own rule dict from shadows.CHALLENGERS, called as shadows.run_challenger calls it live, under
USDJPY's shadow-book settings (shadows.asset_cfg("USDJPY", cfg)). USDJPY's own group is the reference (not graded).
Research only: it changes no engine file, no config and nothing under data/.

    py -3 -X utf8 research/h169_fx_top_books.py run     # heavy: one job at a time (4 books x 7 markets x 53 replays)

Writes research/out/h169_fx_top_books/{results.json, report.md, trades_<book>_<PAIR>.csv}.
H169_ENGINE_ROOT: the checkout whose engine15/, data/ and H166 bars are read (default: this file's repo).
H169_OUT: where the outputs go (default: research/out/h169_fx_top_books in this file's repo).
"""
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_ROOT = os.environ.get("H169_ENGINE_ROOT", ROOT)
sys.path.insert(0, os.path.join(ENGINE_ROOT, "research"))
sys.path.insert(0, ENGINE_ROOT)

import h166_fx_majors as h166  # noqa: E402  (the harness: bars patch, prepare_group, period, grade, run_main)
from engine15 import data, shadows  # noqa: E402
from engine15.config import CFG  # noqa: E402

OUT = os.environ.get("H169_OUT", os.path.join(ROOT, "research", "out", "h169_fx_top_books"))
BOOKS = ("b_trail", "b_targets", "b_ema20_1h_t1", "b_sma20_1h_t1")
PAIRS, REF, RULES_OF = h166.PAIRS, h166.REF, h166.RULES_OF
COSTS, CONTROLS, SEED, LAST_YEAR = h166.COSTS, h166.CONTROLS, h166.SEED, h166.LAST_YEAR
ENGINE_FILES = ("shadows.py", "exits.py", "backtest.py", "policy.py", "live.py", "config.py")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def run_shadow(prep, a, lo, hi, name, aux, times_ms, odds=None, cost_mult=1.0):
    """shadows.run_challenger's own call for a plain book, with two differences the study registered: the settings are
    USDJPY's (asset_cfg(RULES_OF, ...) instead of the pair's own name, which CFG does not know), and the fee per side
    can be multiplied (run_book's cost_mult; shadows.run reads the fee from cfg["cost_side"] only)."""
    spec = shadows.CHALLENGERS[name]
    cfg = shadows.asset_cfg(RULES_OF, dict(prep["cfg"], **spec["cfg"]))
    cfg["cost_side"] = cfg["cost_side"] * cost_mult
    inp = shadows.book_inputs(prep, a)
    tgt = aux["targets"]
    return shadows.run(inp["px"], inp["odds"] if odds is None else odds, inp["shock"], inp["tide"], inp["unit"], cfg,
                       lo, hi, bias=inp["bias"], guard=inp["guard"], rule=spec["rule"], aux=aux, times_ms=times_ms,
                       row_of=lambda k: tgt.iloc[k] if len(tgt.columns) else pd.Series(dtype=float))


def read_group(prep, graded, log, res_key, res, save):
    times = prep["times"]
    lo, hi = int(prep["birth_idx"]), len(times)
    mid = int(times.searchsorted(times[lo] + (times[hi - 1] - times[lo]) / 2))
    ly = max(int(times.searchsorted(pd.Timestamp(LAST_YEAR, tz="UTC"))), lo)
    times_ms = data.to_ms(times)
    span = {"window": [str(times[lo]), str(times[hi - 1])], "middle": str(times[mid])}
    out = res.setdefault(res_key, {})
    for a in prep["assets"]:
        aux = shadows.aux_from_ev(prep["ev"][a], prep["px"][a])
        c, o = prep["px"][a]["close"], prep["px"][a]["open"]
        seg = c[lo:hi] / o[lo]
        hold = {"gain_pct": round(float(seg[-1] - 1) * 100, 2),
                "worst_fall_pct": round(float((seg / np.maximum.accumulate(seg) - 1).min()) * 100, 2)}
        # the check: H166's own main book again, on this prep
        m = h166.period(h166.run_main(prep, a, lo, hi), times, lo, hi, lo)
        res["main_check"][a] = {"gain_pct": m["gain_pct"], "worst_fall_pct": m["worst_fall_pct"], "trades": m["trades"]}
        log("%s: H166 main book again: gain %.2f%%, worst fall %.2f%%, %d trades" % (
            a, m["gain_pct"], m["worst_fall_pct"], m["trades"]))
        for name in BOOKS:
            t0 = time.time()
            b = run_shadow(prep, a, lo, hi, name, aux, times_ms)
            r = {"periods": {"all": h166.period(b, times, lo, hi, lo), "h1": h166.period(b, times, lo, mid, lo),
                             "h2": h166.period(b, times, mid, hi, lo),
                             "from_" + LAST_YEAR: h166.period(b, times, ly, hi, lo)},
                 "gain_at_cost_x": {}, "buy_and_hold": hold}
            for mult in COSTS:
                bm = run_shadow(prep, a, lo, hi, name, aux, times_ms, cost_mult=mult)
                r["gain_at_cost_x"][str(mult)] = h166.period(bm, times, lo, hi, lo)["gain_pct"]
            rng = np.random.RandomState(SEED)                    # per book and pair: the same 50 shifts as H166's pair
            month = 30 * 96
            draws = []
            for _ in range(CONTROLS):
                k = int(rng.randint(month, max(hi - lo - month, month + 1)))
                od = prep["odds"][a].copy()
                od[lo:hi] = np.roll(od[lo:hi], k, axis=0)
                draws.append(h166.period(run_shadow(prep, a, lo, hi, name, aux, times_ms, odds=od),
                                         times, lo, hi, lo)["gain_pct"])
            d = np.array(draws)
            mine = r["periods"]["all"]["gain_pct"]
            r["shifted"] = {"draws": int(len(d)), "median_gain_pct": round(float(np.median(d)), 2),
                            "p95_gain_pct": round(float(np.percentile(d, 95)), 2),
                            "beats_pct": round(float((mine > d).mean() * 100), 1)}
            wo = b["trades"]
            wo = wo[wo.why_out != "OPEN"]
            r["exits"] = dict((str(k), int(v)) for k, v in wo.why_out.value_counts().items())
            if graded:
                r["legs"], r["passes"] = h166.grade(r)
            tr = b["trades"].copy()
            tr.insert(0, "time_in", times[tr.i_in.values].astype(str))
            tr.insert(1, "time_out", times[np.minimum(tr.i_out.values, hi - 1)].astype(str))
            tr.to_csv(os.path.join(OUT, "trades_%s_%s.csv" % (name, a)), index=False)
            out.setdefault(name, {})[a] = r
            save()
            log("%s %s: gain %.2f%%, worst fall %.2f%%, %d trades; halves %.2f / %.2f; x2.2 %.2f; beats %.0f%% of "
                "shifted%s (%.0f s)" % (
                    name, a, mine, r["periods"]["all"]["worst_fall_pct"], r["periods"]["all"]["trades"],
                    r["periods"]["h1"]["gain_pct"], r["periods"]["h2"]["gain_pct"], r["gain_at_cost_x"]["2.2"],
                    r["shifted"]["beats_pct"],
                    (" -> PASS" if r.get("passes") else " -> no pass") if graded else " (reference)", time.time() - t0))
    return span


def cmd_run():
    os.makedirs(OUT, exist_ok=True)
    log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)   # noqa: E731
    h166_res = json.load(open(os.path.join(h166.OUT, "results.json"), encoding="utf-8"))
    graded = [p for p in PAIRS if p not in h166_res["not_graded"]]
    res = {"registered": "H169, research/HYPOTHESES.md", "version": CFG["version"], "h166_version": h166_res["version"],
           "rules_of": RULES_OF, "engine_root": ENGINE_ROOT,
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "books": dict((n, {"rule": shadows.CHALLENGERS[n]["rule"], "cfg": shadows.CHALLENGERS[n]["cfg"],
                              "title": shadows.CHALLENGERS[n]["title"]}) for n in BOOKS),
           "book_settings": dict((k, shadows.asset_cfg(RULES_OF, dict(CFG)).get(k))
                                 for k in ("cost_side", "leverage_cap", "fill_delay_bars", "early_fill")),
           "bars_sha256": dict((p, sha(os.path.join(h166.BARS_DIR, "%s_15m.csv" % p.lower()))) for p in PAIRS),
           "engine_sha256": dict((f, sha(os.path.join(ENGINE_ROOT, "engine15", f))) for f in ENGINE_FILES),
           "not_graded": [p for p in PAIRS if p not in graded], "main_check": {},
           "h166_main": dict(list(h166_res["pairs"].items()) + list(h166_res["reference"].items())),
           "h166_span": h166_res["span"], "h166_reference_span": h166_res["reference_span"]}

    def save():
        with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1, default=str)

    h166._patch_markets()
    prep, end = h166.prepare_group(graded, True, log)
    res["last_session"] = end
    res["span"] = read_group(prep, True, log, "pairs", res, save)
    del prep
    ref, _ = h166.prepare_group([REF], False, log)
    res["reference_span"] = read_group(ref, False, log, "reference", res, save)
    chk = {}
    for a, m in res["main_check"].items():
        w = res["h166_main"][a]["periods"]["all"]
        chk[a] = bool(m["gain_pct"] == w["gain_pct"] and m["trades"] == w["trades"]
                      and m["worst_fall_pct"] == w["worst_fall_pct"])
    res["main_check_same_as_h166"] = chk
    res["same_window_as_h166"] = bool(res["span"] == res["h166_span"] and res["reference_span"] == res["h166_reference_span"])
    res["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    save()
    write_report(res)


HEAD = ["| Market | Book | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats shifted | Hold % | Passes |",
        "|---|---|---|---|---|---|---|---|---|---|---|"]


def _row(a, book, r, passes):
    p = r["periods"]
    return "| %s | %s | %+.2f | %.2f | %d | %+.2f | %+.2f | %+.2f | %.0f%% | %+.2f | %s |" % (
        a, book, p["all"]["gain_pct"], p["all"]["worst_fall_pct"], p["all"]["trades"], p["h1"]["gain_pct"],
        p["h2"]["gain_pct"], r["gain_at_cost_x"]["2.2"], r["shifted"]["beats_pct"], r["buy_and_hold"]["gain_pct"], passes)


def write_report(res):
    bad = [a for a, ok in res["main_check_same_as_h166"].items() if not ok]
    L = ["# H169: the top forward books on the six FX majors in history (USDJPY's shadow-book settings)", "",
         "Engine %s (H166 ran %s). Window %s to %s (middle %s). Not graded (data): %s." % (
             res["version"], res["h166_version"], res["span"]["window"][0], res["span"]["window"][1],
             res["span"]["middle"], ", ".join(res["not_graded"]) or "none"), "",
         "Check: H166's main book replayed again on this run's inputs gives H166's gain, worst fall and trades on %s. "
         "Window the same as H166's: %s." % (
             "every market" if not bad else "every market EXCEPT %s (the comparison with H166 is void there)" % ", ".join(bad),
             "yes" if res["same_window_as_h166"] else "NO"), "",
         "Settings for every book and pair: cost %s a side, leverage cap %s, no fill delay, no early fill. "
         "Pass = gain above 0, both halves above 0, above 0 at 2.2x costs, beats 90%% of 50 shifted-odds draws." % (
             res["book_settings"]["cost_side"], res["book_settings"]["leverage_cap"]), ""]
    npass = [(n, a) for n in BOOKS for a, r in res["pairs"][n].items() if r["passes"]]
    L += ["**Passing cells: %d of %d.** %s" % (
        len(npass), sum(len(res["pairs"][n]) for n in BOOKS),
        ", ".join("%s on %s" % x for x in npass) if npass else "No book passes on any pair."), "",
        "## Gain % at a glance", "", "| Market | main (H166) | " + " | ".join(BOOKS) + " |",
        "|---|" + "---|" * (len(BOOKS) + 1)]
    markets = [(a, "pairs") for a in res["pairs"][BOOKS[0]]] + [(a, "reference") for a in res["reference"][BOOKS[0]]]
    for a, key in markets:
        L.append("| %s | %+.2f | %s |" % (
            a + (" (reference)" if key == "reference" else ""), res["h166_main"][a]["periods"]["all"]["gain_pct"],
            " | ".join("%+.2f" % res[key][n][a]["periods"]["all"]["gain_pct"] for n in BOOKS)))
    for n in BOOKS:
        L += ["", "## %s: %s" % (n, res["books"][n]["title"]), "", "Rule `%s`." % json.dumps(res["books"][n]["rule"]), ""]
        L += HEAD
        for a, key in markets:
            r = res[key][n][a]
            tag = a + (" (reference)" if key == "reference" else "")
            L.append(_row(tag, n, r, ("yes" if r["passes"] else "no") if "passes" in r else "-"))
            L.append(_row(tag, "main (H166)", res["h166_main"][a], "no" if key == "pairs" else "-"))
        L += ["", "How its trades ended (all rows, six pairs): " + ", ".join(
            "%s %d" % (k, v) for k, v in sorted(
                pd.DataFrame([res["pairs"][n][a]["exits"] for a in res["pairs"][n]]).fillna(0).sum().items(),
                key=lambda kv: -kv[1])) + "."]
    L += ["", "History can reject, never prove. Nothing here reaches the page, the signals, the vault or any member."]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "run":
        cmd_run()
    elif cmd == "report":
        write_report(json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8")))
    else:
        sys.exit(__doc__)
