# -*- coding: utf-8 -*-
"""H145 (registered 7 Dec 2026, before this file): a first look at a stricter opening-Lead bar for the trail Setups
book's shorts (H133 live trades, both coins; a filter on the book's own shorts, not a re-run).

    python research/h145_short_bar.py --out <folder>
"""
import argparse
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h126_bounce_add as h126  # noqa: E402
import h135_long_rules as h135  # noqa: E402

BARS = (None, 5.0, 7.5, 10.0, 12.5)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    S = []
    for c in h135.COINS:
        t = pd.read_csv(os.path.join(h135.H133, "trades_live_%s.csv" % c))
        t["coin"] = c
        S.append(t[t.side == -1])
    S = pd.concat(S, ignore_index=True)
    res, held = {"bars": {}}, []
    for b in BARS:
        x = S if b is None else S[S.lead_dir >= b]
        h1, h2 = float(x[x.t_in_ms < h135.MID_MS].r_mult.sum()), float(x[x.t_in_ms >= h135.MID_MS].r_mult.sum())
        name = "V0_all" if b is None else "B%.1f" % b
        ok = b is not None and len(x) >= 100 and h1 > 0 and h2 > 0
        res["bars"][name] = {"shorts": int(len(x)), "sum_r": float(x.r_mult.sum()), "h1": h1, "h2": h2,
                             "holdout": float(x[x.t_in_ms >= h135.HOLD_MS].r_mult.sum()),
                             "worst_fall_r": h126.fall_r(x.t_out_ms.values, x.r_mult.values),
                             "coins": {c: float(x[x.coin == c].r_mult.sum()) for c in h135.COINS}, "holds": ok}
        if ok:
            held.append(name)
        v = res["bars"][name]
        print("%-7s holds %-5s | %4d shorts %+.1fR | h1 %+.1fR h2 %+.1fR hold %+.1fR | fall %.1fR | BTC %+.1fR ETH %+.1fR"
              % (name, ok, v["shorts"], v["sum_r"], h1, h2, v["holdout"], v["worst_fall_r"], v["coins"]["BTCUSDT"],
                 v["coins"]["ETHUSDT"]))
    res["verdict"] = held[0] if held else "no short bar shown to hold"
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    print("VERDICT", res["verdict"])


if __name__ == "__main__":
    main()
