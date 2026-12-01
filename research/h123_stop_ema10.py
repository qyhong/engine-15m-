# -*- coding: utf-8 -*-
"""H123 (registered 1 Dec 2026 before this file): the trail book's stop never inside the daily EMA10. Trade-level replay of
the recorded b_trail trades on BTC and ETH. Research only; reads files, changes nothing.

    py -3 -X utf8 research/h123_stop_ema10.py --main "C:/Ai Dataset/engine-15m"
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine15 import indicators as ind  # noqa: E402
from engine15.sources import structure  # noqa: E402

ARM_R, TRAIL_ATR = 1.0, 2.0
MID, HOLDOUT = pd.Timestamp("2023-06-08"), pd.Timestamp("2025-11-11")
BAR = pd.Timedelta(minutes=15)


def load(main, sym):
    d = pd.read_csv(os.path.join(main, "data", "%s_15m.csv" % sym.lower()), usecols=["ts_ms", "open", "high", "low", "close"])
    d.index = pd.to_datetime(d["ts_ms"], unit="ms")
    d = d[~d.index.duplicated(keep="last")].sort_index()
    _, hi, lo = structure.swings(d["high"].values, d["low"].values, structure.SWING_K["15m"])
    atr = ind.atr_wilder(d).values
    day = d["close"].resample("1D").last().dropna()
    e = pd.Series(np.nan, index=day.index)
    v = day.values
    if len(v) >= 10:
        x = v[:10].mean()
        e.iloc[9] = x
        for i in range(10, len(v)):
            x = v[i] * 2 / 11 + x * 9 / 11
            e.iloc[i] = x
    return d, hi, lo, atr, e.shift(1)                              # e.shift(1): the last CLOSED day at each day's start


def simulate(d, hi, lo, atr, i0, end_i, end_px, side, entry, stop0, arm_dist):
    """-> (exit price, exit bar, 'STOP' | 'TRAIL' | 'END'). Bars i0 .. end_i-1 are live; at end_i the trade closes at end_px."""
    o, h, l, c = (d[k].values for k in ("open", "high", "low", "close"))
    stop, on = stop0, False
    for i in range(i0, end_i):
        if (l[i] <= stop) if side > 0 else (h[i] >= stop):
            px = min(o[i], stop) if side > 0 else max(o[i], stop)
            return px, i, "TRAIL" if on else "STOP"
        if not on and side * ((h[i] if side > 0 else l[i]) - entry) >= ARM_R * arm_dist:
            on = True
        if on:
            t = c[i] - side * TRAIL_ATR * atr[i]
            sw = lo[i] if side > 0 else hi[i]
            if sw == sw and side * (c[i] - sw) > 0:
                t = max(t, sw) if side > 0 else min(t, sw)
            if t == t:
                stop = max(stop, t) if side > 0 else min(stop, t)
    return end_px, end_i, "END"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", required=True)
    a = ap.parse_args()
    tr = pd.read_csv(os.path.join(a.main, "research", "out", "b_trail_history", "trades.csv"), comment="#")
    out, gate, rows = [], {}, []
    for sym in ("BTCUSDT", "ETHUSDT"):
        d, hi, lo, atr, ema = load(a.main, sym)
        t = tr[tr["market"] == sym].copy()
        t["ti"] = pd.to_datetime(t["time_in"])
        t["to"] = pd.to_datetime(t["time_out"])
        t = t.sort_values("ti").reset_index(drop=True)
        pos = pd.Series(np.arange(len(d)), index=d.index)
        ok = same = 0
        for k, r in t.iterrows():
            if r["ti"] not in pos.index or r["to"] not in pos.index:
                continue
            side = 1 if r["side"] == "LONG" else -1
            i0, dist = int(pos[r["ti"]]), abs(r["entry"] - r["stop"])
            if not dist > 0 or r["at_handover"] == 1:
                continue
            fee = r["fees_usd"] / (r["qty"] * (r["entry"] + r["exit"]))
            own = r["why_out"] in ("STOP", "TRAIL")
            if own:                                                # ends by its stop or trail: next recorded entry at the latest
                nxt = t["ti"].iloc[k + 1] if k + 1 < len(t) else d.index[-1]
                end_i = int(pos[nxt]) if nxt in pos.index else len(d) - 1
                end_px = t["entry"].iloc[k + 1] if k + 1 < len(t) else d["close"].values[end_i]
                end_i = max(end_i, i0 + 1)
            else:
                end_i, end_px = max(int(pos[r["to"]]), i0), r["exit"]
            day = r["ti"].normalize()
            E = ema.get(day, np.nan)
            beyond = E == E and ((E > r["entry"] and side < 0) or (E < r["entry"] and side > 0)) and abs(E - r["entry"]) > dist
            new = abs(E - r["entry"]) if beyond else dist
            stop_new = r["entry"] - side * new if beyond else r["stop"]
            R = {}
            px, i, why = simulate(d, hi, lo, atr, i0, end_i, end_px, side, r["entry"], r["stop"], dist)
            R["base"] = (px, why, 1.0)
            if own:
                ok += 1
                same += int(d.index[i] == r["to"] and abs(px - r["exit"]) <= 1e-6 * abs(px) + 1e-9)
            if beyond:
                for name, arm in (("V1", dist), ("V2", new)):
                    px, i, why = simulate(d, hi, lo, atr, i0, end_i, end_px, side, r["entry"], stop_new, arm)
                    R[name] = (px, why, dist / new)
            else:
                R["V1"] = R["V2"] = R["base"]
            R["V3"] = R["V1"] if not beyond or new <= 2.0 * dist else (None, "SKIP", 0.0)
            res = {"asset": sym, "time_in": r["ti"], "changed": bool(beyond), "wider": new / dist}
            for name, (px, why, size) in R.items():
                res[name] = 0.0 if px is None else size * (side * (px - r["entry"]) - fee * (r["entry"] + px)) / dist
                res[name + "_why"] = why
            rows.append(res)
        gate[sym] = {"trail_or_stop_trades": ok, "reproduced": same, "share": round(same / max(ok, 1), 4)}
    x = pd.DataFrame(rows)
    print("GATE (the simulator against the recorded exits):", json.dumps(gate))

    def stats(q, name):
        r = q.loc[q[name + "_why"] != "SKIP", name].values
        cs = np.cumsum(r)
        dd = (np.maximum.accumulate(np.r_[0.0, cs])[1:] - cs).max() if len(r) else 0.0
        return {"n": int(len(r)), "sum_R": round(float(r.sum()), 1), "won": round(float((r > 0).mean()) if len(r) else 0, 3),
                "mean_R": round(float(r.mean()) if len(r) else 0, 4), "worst_dd_R": round(float(dd), 1)}
    ep = [("first half", x["time_in"] < MID), ("second half", x["time_in"] >= MID), ("holdout", x["time_in"] >= HOLDOUT)]
    table = {}
    for who, m in (("pooled", x["asset"] != ""), ("BTC", x["asset"] == "BTCUSDT"), ("ETH", x["asset"] == "ETHUSDT")):
        table[who] = {"all": {n: stats(x[m].sort_values("time_in"), n) for n in ("base", "V1", "V2", "V3")}}
        for nm, e in ep:
            table[who][nm] = {n: stats(x[m & e].sort_values("time_in"), n) for n in ("base", "V1", "V2", "V3")}
    ch = x[x["changed"]]
    info = {"trades": int(len(x)), "stop_changed": int(len(ch)), "share_changed": round(float(x["changed"].mean()), 3),
            "median_wider": round(float(ch["wider"].median()), 2) if len(ch) else None,
            "share_wider_than_2x": round(float((ch["wider"] > 2).mean()), 3) if len(ch) else None}
    p = table["pooled"]
    vd = {"first_half_ok": p["first half"]["V1"]["sum_R"] >= p["first half"]["base"]["sum_R"],
          "second_half_ok": p["second half"]["V1"]["sum_R"] >= p["second half"]["base"]["sum_R"],
          "dd_ok": p["all"]["V1"]["worst_dd_R"] <= 1.10 * p["all"]["base"]["worst_dd_R"]}
    vd["verdict"] = "not worse than today's stop" if all(vd.values()) else "not shown to be better"
    print(json.dumps({"info": info, "table": table, "V1_checks": vd}, indent=1))
    od = os.path.join(ROOT, "research", "out", "h123_stop_ema10")
    os.makedirs(od, exist_ok=True)
    x.to_csv(os.path.join(od, "trades.csv"), index=False)
    with open(os.path.join(od, "result.json"), "w", encoding="utf-8") as fh:
        json.dump({"gate": gate, "info": info, "table": table, "V1_checks": vd}, fh, indent=1)


if __name__ == "__main__":
    main()
