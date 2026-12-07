# -*- coding: utf-8 -*-
"""H148 (registered 7 Dec 2026, 21:22 UTC, before this file): crash test of the members' book. Block bootstrap of the
H135 A trades (blocks of 10, one year of trades a path, 10,000 paths). Descriptive; changes nothing.

    python research/h148_member_crash.py --out <folder>
"""
import argparse
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h143_member_brake as h143  # noqa: E402

PATHS, BLOCK, SEED = 10000, 10, 148
PCTS = (5, 50, 95, 99)


def fall_and_run(r):
    c = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], c]))[1:]
    fall = float(np.max(peak - c)) if len(c) else 0.0
    run = best = 0
    for x in r:
        run = run + 1 if x <= 0 else 0
        best = max(best, run)
    return fall, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    L = h143.members()
    r = L.r_mult.values.astype(float)
    years = (L.t_in_ms.max() - L.t_in_ms.min()) / (365.25 * 86400000.0)
    per_year = int(round(len(r) / years))
    h_fall, h_run = fall_and_run(r)
    rng = np.random.default_rng(SEED)
    nb = int(np.ceil(per_year / BLOCK))
    falls, runs, sums = np.empty(PATHS), np.empty(PATHS), np.empty(PATHS)
    for i in range(PATHS):
        starts = rng.integers(0, len(r) - BLOCK + 1, nb)
        path = np.concatenate([r[s:s + BLOCK] for s in starts])[:per_year]
        falls[i], runs[i] = fall_and_run(path)
        sums[i] = path.sum()
    pc = lambda x: dict(("p%d" % p, round(float(np.percentile(x, p)), 2)) for p in PCTS)
    res = {"trades": int(len(r)), "years": round(years, 2), "per_year": per_year, "sum_r": round(float(r.sum()), 2),
           "won_pct": round(float(100 * np.mean(r > 0)), 1),
           "history": {"worst_fall_r": round(h_fall, 2), "longest_losing_run": int(h_run)},
           "paths": PATHS, "block": BLOCK,
           "worst_fall_r": pc(falls), "longest_losing_run": pc(runs), "year_sum_r": pc(sums),
           "share_years_losing": round(float(np.mean(sums < 0)), 3),
           "account_pct_fall": dict(("risk_%d%%" % k, dict((p, round(v * k, 1)) for p, v in pc(falls).items()))
                                    for k in (1, 2))}
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
