# -*- coding: utf-8 -*-
"""H124 (registered 1 Dec 2026 before this file): H67's 30-day trend filter and H68's wait after a stop-out as subsets of the
recorded b_trail trades. Research only.

    py -3 -X utf8 research/h124_trail_filters.py --main "C:/Ai Dataset/engine-15m"
"""
import argparse
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MID, HOLDOUT = pd.Timestamp("2023-06-08"), pd.Timestamp("2025-11-11")
PRIMARY = ("BTCUSDT", "ETHUSDT")


def against_30d(main, sym, times, sides):
    """True where the trade is on the side against the market's own 30-day move, read at the close before the entry."""
    d = pd.read_csv(os.path.join(main, "data", "%s_15m.csv" % sym.lower()), usecols=["ts_ms", "close"])
    d.index = pd.to_datetime(d["ts_ms"], unit="ms")
    d = d[~d.index.duplicated(keep="last")].sort_index()
    ms, c = d.index.values, d["close"].values
    out = np.zeros(len(times), dtype=bool)
    for k, (t, s) in enumerate(zip(times, sides)):
        i = int(np.searchsorted(ms, np.datetime64(t))) - 1         # the last bar that opened before the entry's bar: its close is the decision
        if i < 0:
            continue
        j = int(np.searchsorted(ms, ms[i] - np.timedelta64(30, "D")))
        if j >= i or ms[j] - (ms[i] - np.timedelta64(30, "D")) > np.timedelta64(2, "D"):
            continue
        mv = c[i] - c[j]
        out[k] = (mv > 0 and s < 0) or (mv < 0 and s > 0)
    return out


def wait_skips(t):
    """H68: after a plain STOP, skip FORCED entries until an ENTER or FLIP entry (which is taken)."""
    skip, waiting = np.zeros(len(t), dtype=bool), False
    for k, (wi, wo) in enumerate(zip(t["why_in"], t["why_out"])):
        if waiting and wi == "FORCED":
            skip[k] = True
            continue                                               # skipped trade: nothing happened, the wait goes on
        waiting = False if wi in ("ENTER", "FLIP") else waiting
        if wo == "STOP":
            waiting = True
    return skip


def stats(r):
    r = np.asarray(r, float)
    cs = np.cumsum(r)
    dd = (np.maximum.accumulate(np.r_[0.0, cs])[1:] - cs).max() if len(r) else 0.0
    return {"n": int(len(r)), "won": round(float((r > 0).mean()), 3) if len(r) else 0, "sum_R": round(float(r.sum()), 1),
            "mean_R": round(float(r.mean()), 4) if len(r) else 0, "worst_dd": round(float(dd), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", required=True)
    a = ap.parse_args()
    t = pd.read_csv(os.path.join(a.main, "research", "out", "b_trail_history", "trades.csv"), comment="#")
    t["ti"] = pd.to_datetime(t["time_in"])
    frames = []
    for sym, g in t.groupby("market"):
        g = g.sort_values("ti").reset_index(drop=True)
        side = np.where(g["side"] == "LONG", 1, -1)
        g["A"] = ~against_30d(a.main, sym, g["ti"].values, side)
        g["B"] = ~wait_skips(g)
        g["C"] = g["A"] & g["B"]
        g["all"] = True
        frames.append(g)
    x = pd.concat(frames).sort_values("ti").reset_index(drop=True)
    x = x[x["at_handover"] == 0]
    periods = {"all": x["ti"] < pd.Timestamp("2099-01-01"), "h1": x["ti"] < MID, "h2": x["ti"] >= MID, "holdout": x["ti"] >= HOLDOUT}
    out = {}
    for name, m in (("BTC+ETH", x["market"].isin(PRIMARY)), ("BTC", x["market"] == "BTCUSDT"), ("ETH", x["market"] == "ETHUSDT"),
                    ("other six", ~x["market"].isin(PRIMARY))):
        out[name] = {p: {k: stats(x[m & q & x[k]]["r"]) for k in ("all", "A", "B", "C")} for p, q in periods.items()}
    p = out["BTC+ETH"]
    verdicts = {}
    for k in ("A", "B", "C"):
        ok = (p["h1"][k]["sum_R"] > p["h1"]["all"]["sum_R"], p["h2"][k]["sum_R"] > p["h2"]["all"]["sum_R"],
              p["h1"][k]["mean_R"] > 0, p["h2"][k]["mean_R"] > 0, p["all"][k]["worst_dd"] <= p["all"]["all"]["worst_dd"])
        verdicts[k] = {"checks (sum h1, sum h2, mean h1, mean h2, dd)": [bool(q) for q in ok],
                       "verdict": "survives on the trail book" if all(ok) else "does not survive"}
    for who, q in out.items():
        print("==", who)
        for per, tab in q.items():
            print("  %-8s" % per, {k: (v["n"], v["sum_R"], v["mean_R"], v["worst_dd"]) for k, v in tab.items()})
    print(json.dumps(verdicts, indent=1))
    od = os.path.join(ROOT, "research", "out", "h124_trail_filters")
    os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "result.json"), "w", encoding="utf-8") as fh:
        json.dump({"table": out, "verdicts": verdicts}, fh, indent=1)


if __name__ == "__main__":
    main()
