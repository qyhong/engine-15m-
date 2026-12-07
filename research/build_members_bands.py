# -*- coding: utf-8 -*-
"""Build engine15/members_bands.json for the members' drift alarm (engine15/members_view.py; plan M1 + M10, owner 7 Dec
2026: "Ok do the 10 tasks"). The members' rule (members_view.decide: longs, Lead strictly above 5.0 BTC / 3.0 ETH, the
FORCED re-entry skip after a losing first stop) on the trail Setups book's history (H133 live run, costs in), BTC and
ETH pooled; every run of WINDOW joined trades in a row (exit order): 5th and 10th percentile of summed R and share won.
Research only; the alarm reads the json.

    python research/build_members_bands.py
"""
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine15 import members_view as mv  # noqa: E402

SRC = os.path.join(ROOT, "research", "out", "h133_centred_prior")
OUT = os.path.join(ROOT, "engine15", "members_bands.json")
WINDOW = 20


def utc(ms):
    return datetime.fromtimestamp(ms / 1000.0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def joined_trades():
    out, skipped = [], {}
    for c in mv.MARKETS:
        t = pd.read_csv(os.path.join(SRC, "trades_live_%s.csv" % c)).sort_values("t_in_ms", kind="stable")
        done = []
        for row in t.itertuples():
            side = "LONG" if row.side == 1 else "SHORT"
            lead = None if pd.isna(row.lead_dir) else float(row.lead_dir) * (1 if side == "LONG" else -1)
            op = utc(row.t_in_ms)
            # history's exits: "STOP" = the first stop (never trailed), "TRAIL" = moved, "FLIP" = the book's own close
            prior = done[-1] if done else None
            joined, why = mv.decide(c, side, op, lead, row.why_in, prior)          # shorts never join
            done.append({"symbol": c, "opened_utc": op, "closed_utc": utc(row.t_out_ms), "r": float(row.r_mult),
                         "why_out": row.why_out, "joined": joined, "t_out_ms": int(row.t_out_ms)})
            why = "Lead not above the bar" if "not above" in why else why
            skipped[why] = skipped.get(why, 0) + 1
        out += [x for x in done if x["joined"]]
    return sorted(out, key=lambda x: x["t_out_ms"]), skipped


def main():
    tr, skipped = joined_trades()
    r = np.array([x["r"] for x in tr], float)
    s = pd.Series(r)
    sums = s.rolling(WINDOW).sum().dropna().values
    won = (s > 0).astype(float).rolling(WINDOW).mean().dropna().values * 100
    cum = np.concatenate([[0.0], np.cumsum(r)])
    doc = {"note": "Members' drift alarm band: the members' join rule (engine15/members_view.decide) on the trail Setups "
                   "book's history (H133 live run, costs in), BTC and ETH pooled, runs of %d joined trades in a row. "
                   "Built by research/build_members_bands.py." % WINDOW,
           "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "book": "b_trail_setups (members' rule)", "markets": list(mv.MARKETS), "bars": mv.BARS, "window": WINDOW,
           "history_trades": int(len(r)), "history_runs": int(len(sums)), "history_sum_r": round(float(r.sum()), 2),
           "decisions": skipped,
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
