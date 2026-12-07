# -*- coding: utf-8 -*-
"""H144 (registered 7 Dec 2026, before this file): a falling-market filter on the VIP members' BTC/ETH longs (H135 A).
Daily closes are built from the engine's 15-minute bars; a trade's filter reads closed days before its entry day only.

    python research/h144_falling_filter.py --bars <folder with btcusdt_15m.csv, ethusdt_15m.csv> --out <folder>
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

import h126_bounce_add as h126  # noqa: E402
import h135_long_rules as h135  # noqa: E402
import h143_member_brake as h143  # noqa: E402

FILTERS = ("V0", "S200", "S50", "M30")


def daily(bars_dir, coin):
    b = pd.read_csv(os.path.join(bars_dir, "%s_15m.csv" % coin.lower()), usecols=["ts_ms", "close"])
    s = pd.Series(b.close.values.astype(float), index=pd.to_datetime(b.ts_ms, unit="ms", utc=True))
    return s.resample("1D").last().dropna()


def passes(d, t_in_ms, kind):
    day = pd.Timestamp(t_in_ms, unit="ms", tz="UTC").normalize()
    c = d[d.index < day]                                         # closed days before the entry day
    if kind == "V0":
        return True
    if kind == "S200":
        return len(c) >= 200 and c.iloc[-1] > c.iloc[-200:].mean()
    if kind == "S50":
        return len(c) >= 50 and c.iloc[-1] > c.iloc[-50:].mean()
    return len(c) >= 31 and c.iloc[-1] > c.iloc[-31]             # M30


def stats(x):
    seg = lambda m: float(x[m].r_mult.sum())  # noqa: E731
    return {"trades": int(len(x)), "sum_r": float(x.r_mult.sum()), "h1": seg(x.t_in_ms < h135.MID_MS),
            "h2": seg(x.t_in_ms >= h135.MID_MS), "holdout": seg(x.t_in_ms >= h135.HOLD_MS),
            "worst_fall_r": h126.fall_r(x.t_out_ms.values, x.r_mult.values),
            "coins": {c: float(x[x.coin == c].r_mult.sum()) for c in h135.COINS}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    L = h143.members()
    D = {c: daily(a.bars, c) for c in h135.COINS}
    res = {"filters": {}}
    for k in FILTERS:
        keep = np.array([passes(D[r.coin], r.t_in_ms, k) for r in L.itertuples()])
        res["filters"][k] = stats(L[keep])
    v0 = res["filters"]["V0"]
    verdict = {}
    for k, v in res["filters"].items():
        if k == "V0":
            continue
        ok = (v["h1"] >= 0.9 * v0["h1"] and v["h2"] >= 0.9 * v0["h2"] and v["holdout"] >= v0["holdout"] + 3.0
              and v["worst_fall_r"] >= v0["worst_fall_r"])
        verdict[k] = "better" if ok else "not better"
    good = [k for k, w in verdict.items() if w == "better"]
    res["verdict"], res["pick"] = verdict, (max(good, key=lambda k: res["filters"][k]["sum_r"]) if good
                                            else "no falling-market filter shown to help")
    json.dump(res, open(os.path.join(a.out, "result.json"), "w"), indent=1)
    for k, v in res["filters"].items():
        print("%-5s %-11s | %3d trades %+.1fR | h1 %+.1fR h2 %+.1fR hold %+.1fR | fall %.1fR | BTC %+.1fR ETH %+.1fR" % (
            k, verdict.get(k, "-"), v["trades"], v["sum_r"], v["h1"], v["h2"], v["holdout"], v["worst_fall_r"],
            v["coins"]["BTCUSDT"], v["coins"]["ETHUSDT"]))
    print("PICK", res["pick"])


if __name__ == "__main__":
    main()
