# -*- coding: utf-8 -*-
"""Build engine15/drift_bands.json for the drift alarm (engine15/drift_watch.py; owner, 7 Dec 2026: "Can we start B and C").
The band: every run of WINDOW trades in a row (exit order) of the trail Setups book on history, BTC and ETH pooled, both
sides (H133's live run, research/out/h133_centred_prior/trades_live_<coin>.csv, costs in), and the 5th and 10th
percentile of the run's summed R and of its share won. Research only; the engine reads the json.

    python research/build_drift_bands.py
"""
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "research", "out", "h133_centred_prior")
OUT = os.path.join(ROOT, "engine15", "drift_bands.json")
WINDOW = 20


def main():
    t = pd.concat([pd.read_csv(os.path.join(SRC, "trades_live_%s.csv" % c)) for c in ("BTCUSDT", "ETHUSDT")])
    r = t.sort_values("t_out_ms", kind="stable").r_mult.values.astype(float)
    s = pd.Series(r)
    sums = s.rolling(WINDOW).sum().dropna().values
    won = (s > 0).astype(float).rolling(WINDOW).mean().dropna().values * 100
    cum = np.concatenate([[0.0], np.cumsum(r)])
    doc = {"note": "Drift alarm band for the trail Setups book (b_trail_setups), BTC and ETH pooled, both sides: runs of "
                   "%d trades in a row on history (H133 live run, costs in). Built by research/build_drift_bands.py." % WINDOW,
           "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "book": "b_trail_setups", "markets": ["BTCUSDT", "ETHUSDT"], "window": WINDOW,
           "history_trades": int(len(r)), "history_runs": int(len(sums)),
           "sum_r_p05": round(float(np.percentile(sums, 5)), 2), "sum_r_p10": round(float(np.percentile(sums, 10)), 2),
           "sum_r_median": round(float(np.median(sums)), 2),
           "won_pct_p05": round(float(np.percentile(won, 5)), 1), "won_pct_p10": round(float(np.percentile(won, 10)), 1),
           "won_pct_median": round(float(np.median(won)), 1),
           "worst_fall_r": round(float(np.min(cum - np.maximum.accumulate(cum))), 2)}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
