"""H147 (registered 7 Dec 2026, research/HYPOTHESES.md): RL tasks 3-5 gate. Do the trained Phase 6 models add anything
over the trend rule alone, long-short or longs only? No retraining: the saved r_missed models, seeds 0-2, 0.10% a side.

    py -3 -X utf8 research/h147_rl_gate.py      -> research/out/h147_rl_gate/result.json

NOT RUN (7 Dec 2026): it needs research/out/rl/phase4_cache, which is gone; see the H147 result in HYPOTHESES.md.
"""
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine15.rl import backtest, benchmarks, costs, phase4, phase5, phase6, report4  # noqa: E402
from engine15.rl.learn6 import add_reference  # noqa: E402

OUT = os.path.join(ROOT, "research", "out", "h147_rl_gate")
BARS_YEAR = 35040.0
EDGE = 0.10


def sharpe(r):
    r = np.asarray(r, float)
    sd = r.std()
    return float(r.mean() / sd * np.sqrt(BARS_YEAR)) if sd > 0 else 0.0


def main():
    t0 = time.time()
    cfg = phase6.load_cfg()
    phase6.check_frozen(cfg)
    seeds = list(cfg["seeds"])
    _, fts = phase5._assets_and_folds(cfg)
    allsp = phase6.specs(cfg)
    sp = dict((k, allsp[k]) for k in ("m_trend", "m_none"))
    out = {"seeds": seeds, "assets": {}}
    for asset in phase6.POOL:
        ctx = phase4.asset_ctx(cfg, asset, True, print)
        add_reference(ctx["A"])
        bars, fund = ctx["bars"], ctx["fund"]
        n = len(bars)
        model = costs.fee_profiles(cfg)[report4.HEAD]
        lo_o, hi_o = ctx["bounds"][0]["te_lo"], ctx["bounds"][-1]["te_hi"]
        d_lo, d_hi = ctx["bounds_dev"][0]["te_lo"], ctx["bounds_dev"][-1]["te_hi"]
        spans = {"DEV": np.zeros(n, bool), "LATE": np.zeros(n, bool)}
        spans["DEV"][d_lo:d_hi] = True
        spans["LATE"][max(d_hi, lo_o):hi_o] = True
        res = phase5.evaluate_asset(cfg, ctx, sp, fts, seeds, print, t0, keep_exec=True)
        ex = res.pop("_exec")
        oos = np.zeros(n, bool)
        oos[lo_o:hi_o] = True
        mom = np.where(oos, benchmarks.all_targets(bars, cfg["benchmarks"])["momentum"].values, 0.0)
        pos = {"T": {"-": mom}, "TL": {"-": np.maximum(mom, 0.0)}, "BH": {"-": oos.astype(float)}}
        for key, vn in (("M", "m_trend"), ("A", "m_none")):
            pos[key] = dict((s, np.asarray(e, float)) for s, e in ex[vn].items())
            pos[key + "L"] = dict((s, np.maximum(np.asarray(e, float), 0.0)) for s, e in ex[vn].items())
        rows = {}
        for key, by_seed in pos.items():
            per = []
            for s, p in sorted(by_seed.items()):
                fr = backtest.run(bars, p, model, fund)["frame"]
                rn = fr["r_net"].values
                per.append(dict((sn, {"sharpe": sharpe(rn[m]), "net_pct": float(100 * (np.prod(1 + rn[m]) - 1)),
                                      "long_share": float(np.mean(p[m] > 0)), "short_share": float(np.mean(p[m] < 0))})
                                for sn, m in spans.items()))
            rows[key] = dict((sn, dict((k, float(np.mean([x[sn][k] for x in per]))) for k in per[0][sn])) for sn in spans)
            rows[key]["by_seed"] = per
        out["assets"][asset] = {"spans": dict((sn, [str(bars.index[np.flatnonzero(m)[0]]), str(bars.index[np.flatnonzero(m)[-1]])])
                                              for sn, m in spans.items()), "rows": rows,
                                "training": res.get("training", {}).get("m_trend")}
        print("%s done (%.0f min)" % (asset, (time.time() - t0) / 60))
        del ctx
    A = out["assets"]

    def beats(x, y):
        return all(A[a]["rows"][x][sn]["sharpe"] >= A[a]["rows"][y][sn]["sharpe"] + EDGE for a in A for sn in ("DEV", "LATE"))
    q1 = beats("M", "T") or beats("A", "T")
    q2 = beats("AL", "TL") or beats("ML", "TL")
    out["verdict"] = {"Q1_ai_adds": q1, "Q2_longs_only_ai_adds": q2,
                      "decision": "propose a Phase 7 retrain to the owner" if (q1 or q2) else "no Phase 7 retrain"}
    out["elapsed_min"] = round((time.time() - t0) / 60, 1)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    for a in A:
        for sn in ("DEV", "LATE"):
            print(a, sn, "  ".join("%s %+.2f (%+.0f%%)" % (k, A[a]["rows"][k][sn]["sharpe"], A[a]["rows"][k][sn]["net_pct"])
                                   for k in ("BH", "T", "M", "A", "TL", "ML", "AL")))
    print("VERDICT", out["verdict"])


if __name__ == "__main__":
    main()
