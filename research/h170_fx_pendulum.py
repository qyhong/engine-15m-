# -*- coding: utf-8 -*-
"""H170: the AI Trading bot's PENDULUM rule (eth-signal-bot/scripts/trio_book.py) on the six FX majors, in history:
A always-on, B range-only (Mind 15's daily `regime`, last closed daily bar). USDJPY beside them as the reference.
Registered in research/HYPOTHESES.md (H170) before any number. Research only: it changes no engine file, no config,
nothing under data/, and it only READS the bot's file (to check that the rule copied here is the bot's).

    py -3 -X utf8 research/h170_fx_pendulum.py check   # the port against the bot's own functions (no trading numbers)
    py -3 -X utf8 research/h170_fx_pendulum.py run     # both variants, the placebo draws, the report

Bars: the six pairs' 15m files of H166 (H170_BARS, default the main checkout's research/out/h166_fx_majors/data) and
data/usdjpy_15m.csv (H170_REF). They are read with data.load(asset, path): nothing here reloads bars through the
sources, so H166's data.path_for patch is not needed. Writes research/out/h170_fx_pendulum/{results.json, report.md,
trades_<PAIR>_<variant>.csv}.
"""
import ast
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine15 import data, indicators as ind  # noqa: E402
from engine15.regime_trust import RANGE_LABELS, TREND_LABELS  # noqa: E402

OUT = os.path.join(ROOT, "research", "out", "h170_fx_pendulum")
MAIN = os.environ.get("H170_MAIN", r"C:\Ai Dataset\engine-15m")
BARS_DIR = os.environ.get("H170_BARS", os.path.join(MAIN, "research", "out", "h166_fx_majors", "data"))
REF_PATH = os.environ.get("H170_REF", os.path.join(MAIN, "data", "usdjpy_15m.csv"))
BOT_DIR = os.environ.get("H170_BOT", r"C:\Ai Dataset\eth-signal-bot\scripts")
PAIRS = ("EURUSD", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD")
REF = "USDJPY"
T0, T1 = pd.Timestamp("2020-01-01", tz="UTC"), pd.Timestamp("2026-12-11", tz="UTC")   # the window, as H166

# ---- the bot's constants (trio_book.py), copied; `check` compares them with the file
CAPITAL = 10000.0
RISK_FRAC = 0.20
MAX_LEV = 3.0
COOLDOWN_H = 48
PEND_TIME_STOP_BARS = 20
B4_LIMIT = 300                 # main(): bars(sym, "4h", 300)
CRON_LAG_S = 12 * 60           # the bot's pass runs 12 minutes past the hour: `now` in its clock comparisons
COST = 0.0001                  # H166's FX cost per side (the bot's crypto cost is 0.0010)
COST_X = 2.2
DRAWS, SEED, MIN_SHIFT = 50, 7, 30

# variant -> (entry gate, regime exit): None | "task" (range = RANGE or TRANSITION) | "strict" (the bot: RANGE only)
VARIANTS = {"A_always_on": (None, None), "B_range_only": ("task", "task"),
            "bot_pendulum_strict": ("strict", "strict"), "bot_baseline_strict": (None, "strict")}
GRADED = ("A_always_on", "B_range_only")


# =====================================================================================
# the bot's rule, copied as written (trio_book.py: stoch_k, atr, pendulum_signal, levels)
# =====================================================================================
def stoch_k(closes, rsi_n=14, st_n=14, k_s=3):
    """StochRSI %K series (Wilder RSI -> stoch -> SMA3), engine-style."""
    if len(closes) < rsi_n + st_n + k_s + 2:
        return []
    au = ad = 0.0
    rsi = []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        up, dn = max(d, 0.0), max(-d, 0.0)
        if i <= rsi_n:
            au += up / rsi_n
            ad += dn / rsi_n
            if i < rsi_n:
                continue
        else:
            au = (au * (rsi_n - 1) + up) / rsi_n
            ad = (ad * (rsi_n - 1) + dn) / rsi_n
        rsi.append(100.0 if ad == 0 else 100.0 - 100.0 / (1.0 + au / ad))
    raw = []
    for i in range(st_n - 1, len(rsi)):
        w = rsi[i - st_n + 1:i + 1]
        lo, hi = min(w), max(w)
        raw.append(50.0 if hi == lo else (rsi[i] - lo) / (hi - lo) * 100.0)
    return [sum(raw[i - k_s + 1:i + 1]) / k_s for i in range(k_s - 1, len(raw))]


def atr(b, n=14):
    trs = []
    for i in range(1, len(b)):
        h, l, pc = b[i][2], b[i][3], b[i - 1][4]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-n:]) / n if len(trs) >= n else 0.0


def pendulum_signal(k4):
    """-> ('LONG'|'SHORT', rule) on the last COMPLETED 4H bar, else None."""
    if len(k4) < 2:
        return None
    prev, now = k4[-2], k4[-1]
    if prev < 20.0 <= now:
        return ("LONG", "pend_k20_up")
    if prev > 80.0 >= now:
        return ("SHORT", "pend_k80_dn")
    return None


def levels(direction, px, a, rule):
    """Declared stops/targets per rule family (the pendulum branch only)."""
    sgn = 1.0 if direction == "LONG" else -1.0
    return {"stop": px - sgn * 2.0 * a,
            "tp": [px + sgn * 1.5 * a, px + sgn * 3.0 * a],
            "tp_frac": [0.50, 1.0], "trail": False}


# =====================================================================================
# bars, the regime, the signals
# =====================================================================================
def _secs(index):
    return (data.to_ms(index) // 1000).astype("int64")


def join_closed(values, period_ms, closes):
    """data.htf_on_15's rule at any set of close times: the last higher bar that had CLOSED by each time."""
    closed_at = values.copy()
    closed_at.index = values.index + pd.Timedelta(milliseconds=period_ms)
    return closed_at.reindex(closes, method="ffill")


def prepare(asset, path):
    df = data.load(asset, path)
    df = df[df.index < T1]
    h1, h4, d1 = data.resample(df, "1h"), data.resample(df, "4h"), data.resample(df, "1D")
    lab_d = ind.regime_daily(d1)                                   # keyed by the daily bar's open
    reg15 = data.htf_on_15(df, "1D", lab_d)                         # the engine's `regime` reading, per 15m row
    tc = h1.index + pd.Timedelta(hours=1)                           # one bot pass per closed 1H bar
    i4 = join_closed(pd.Series(np.arange(len(h4), dtype=float), index=h4.index), data.PERIOD["4h"], tc)
    idd = join_closed(pd.Series(np.arange(len(d1), dtype=float), index=d1.index), data.PERIOD["1D"], tc)
    # ---- the signal and the ATR of every closed 4H bar, on the last 300 closed 4H bars as the bot fetches them
    c4 = [float(x) for x in h4["close"].values]
    b4 = list(zip(_secs(h4.index).tolist(), h4["open"].tolist(), h4["high"].tolist(), h4["low"].tolist(), c4))
    sig, a4 = np.zeros(len(c4), dtype=np.int8), np.zeros(len(c4))
    for i in range(len(c4)):
        lo = max(0, i + 1 - B4_LIMIT)
        s = pendulum_signal(stoch_k(c4[lo:i + 1]))
        sig[i] = 0 if s is None else (1 if s[0] == "LONG" else -1)
        a4[i] = atr(b4[max(lo, i - 14):i + 1]) if i + 1 - lo >= 15 else 0.0   # the last 14 true ranges = the bot's atr(b4)
    labs = [x if isinstance(x, str) else None for x in lab_d.values]
    tcs = _secs(tc)
    s0 = int(np.searchsorted(tcs, int(T0.timestamp()), side="left"))
    return {"asset": asset, "df": df, "h1": h1, "h4": h4, "d1": d1, "lab_d": lab_d, "reg15": reg15, "b4": b4,
            "tc": tcs.tolist(), "hi": h1["high"].tolist(), "lo": h1["low"].tolist(), "cl": h1["close"].tolist(),
            "i4": np.where(np.isfinite(i4.values), i4.values, -1).astype(int).tolist(),
            "idd": np.where(np.isfinite(idd.values), idd.values, -1).astype(int).tolist(),
            "c4s": (_secs(h4.index) + 14400).tolist(), "dcs": (_secs(d1.index) + 86400).tolist(),
            "sig": sig, "atr": a4.tolist(), "labs": labs,
            "in_task": [x in RANGE_LABELS for x in labs], "in_strict": [x == "RANGE" for x in labs], "s0": s0}


# =====================================================================================
# the book: trio_book.main()'s pass, once per closed 1H bar, one pair, one $10,000 book
# =====================================================================================
def simulate(P, sig, gate, rexit, cost, keep=False):
    tc, hi, lo, cl, i4, idd, c4s, dcs, a4 = (P[k] for k in ("tc", "hi", "lo", "cl", "i4", "idd", "c4s", "dcs", "atr"))
    in_gate = P["in_strict"] if gate == "strict" else P["in_task"]
    in_exit = P["in_strict"] if rexit == "strict" else P["in_task"]
    labs = P["labs"]
    equity, pos, cooldown, last_eval = CAPITAL, None, 0, 0
    nav, trades = [], []

    def fill(px, qty):
        nonlocal equity
        pnl = pos["sgn"] * qty * (px - pos["entry"]) - qty * px * cost
        pos["rem"] = max(0.0, pos["rem"] - qty)
        equity += pnl
        return pnl

    def close_out(kind, px, ts):
        nonlocal pos, cooldown
        tot = pos["booked"] + fill(px, pos["rem"])
        cooldown = ts + COOLDOWN_H * 3600
        if keep:
            trades.append({"entry_ts": pos["entry_ts"], "dir": "LONG" if pos["sgn"] > 0 else "SHORT",
                           "entry": pos["entry"], "atr4h": pos["atr"], "stop": pos["stop"], "tp1": pos["tp"][0],
                           "tp2": pos["tp"][1], "qty": pos["qty"], "lev": pos["lev"], "capped": pos["capped"],
                           "regime": pos["regime"], "exit_ts": ts, "exit": kind, "exit_px": px,
                           "tp1_hit": pos["done"][0], "bars_4h": pos["bars_4h"], "pnl": tot,
                           "pnl_pct": tot / pos["eq0"] * 100.0, "r": tot / pos["risk"]})
        else:
            trades.append(pos["entry_ts"])
        pos = None

    for s in range(P["s0"], len(tc)):
        t = tc[s]
        now, px = t + CRON_LAG_S, cl[s]
        if pos is not None:
            sgn = pos["sgn"]
            if t > pos["entry_ts"]:                                  # only 1H bars that closed after the entry
                liq = pos["liq"]
                if liq is not None and ((lo[s] <= liq) if sgn > 0 else (hi[s] >= liq)):
                    close_out("LIQUIDATED", liq, t)
                elif (lo[s] <= pos["stop"]) if sgn > 0 else (hi[s] >= pos["stop"]):
                    close_out("STOP", pos["stop"], t)
                else:
                    for i in (0, 1):
                        if pos["done"][i]:
                            continue
                        tp = pos["tp"][i]
                        if not ((hi[s] >= tp) if sgn > 0 else (lo[s] <= tp)):
                            continue
                        q = pos["rem"] if i == 1 else min(pos["rem"], pos["qty"] * 0.50)
                        pos["booked"] += fill(tp, q)
                        pos["done"][i] = True
                        if pos["rem"] <= 1e-12:
                            close_out("TPFINAL", tp, t)
                            break
            if pos is not None and idd[s] >= 0:                      # daily rule: the regime exit
                dts = dcs[idd[s]]
                if dts > pos["last_1d"] and dts > pos["entry_ts"]:
                    pos["last_1d"] = dts
                    if rexit is not None:
                        pos["off"] = 0 if in_exit[idd[s]] else pos["off"] + 1
                        if pos["off"] >= 2:
                            close_out("REGIME_EXIT", px, now)
            if pos is not None and i4[s] >= 0:                       # the time stop, counted in closed 4H bars
                b4ts = c4s[i4[s]]
                if b4ts > pos["last_4h"]:
                    pos["last_4h"] = b4ts
                    pos["bars_4h"] += 1
                    if pos["bars_4h"] >= PEND_TIME_STOP_BARS:
                        close_out("TIME_STOP", px, now)
        if pos is None and now >= cooldown and i4[s] >= 0:
            j = i4[s]
            if c4s[j] > last_eval:
                last_eval = c4s[j]
                d = idd[s]
                ok = True if gate is None else (d >= 0 and in_gate[d])
                sg, a = (int(sig[j]), a4[j]) if ok else (0, 0.0)
                if sg and a:
                    dist = 2.0 * a
                    qty = (equity * RISK_FRAC) / dist
                    capped = qty * px > equity * MAX_LEV
                    if capped:
                        qty = equity * MAX_LEV / px
                    eq0 = equity
                    ec = qty * px * cost
                    equity -= ec
                    pos = {"sgn": float(sg), "entry": px, "entry_ts": now, "qty": qty, "rem": qty, "atr": a,
                           "stop": px - sg * 2.0 * a, "tp": [px + sg * 1.5 * a, px + sg * 3.0 * a],
                           "done": [False, False], "booked": -ec, "last_1d": 0, "last_4h": c4s[j], "bars_4h": 0,
                           "off": 0, "eq0": eq0, "risk": qty * dist, "capped": capped,
                           "lev": qty * px / equity, "regime": labs[d] if d >= 0 else None,
                           "liq": (px * (1.0 - sg * equity / (qty * px))) if qty * px > equity else None}
        nav.append(equity if pos is None else equity + pos["sgn"] * pos["rem"] * (px - pos["entry"]))
    return np.asarray(nav), trades


# =====================================================================================
# read-outs
# =====================================================================================
def fall_pct(nav, base):
    e = np.concatenate([[float(base)], nav])
    return float(np.min(e / np.maximum.accumulate(e) - 1.0) * 100.0)


def read_book(P, nav, trades):
    tc = np.asarray(P["tc"][P["s0"]:])
    mid_t = int((tc[0] + tc[-1]) // 2)
    m = int(np.searchsorted(tc, mid_t, side="right"))
    nm = float(nav[m - 1])
    tr = pd.DataFrame(trades)
    n = len(tr)
    out = {"gain_pct": round((nav[-1] / CAPITAL - 1) * 100, 2), "worst_fall_pct": round(fall_pct(nav, CAPITAL), 2),
           "trades": n,
           "h1": {"gain_pct": round((nm / CAPITAL - 1) * 100, 2), "worst_fall_pct": round(fall_pct(nav[:m], CAPITAL), 2),
                  "trades": int((tr.entry_ts <= mid_t).sum()) if n else 0},
           "h2": {"gain_pct": round((nav[-1] / nm - 1) * 100, 2), "worst_fall_pct": round(fall_pct(nav[m:], nm), 2),
                  "trades": int((tr.entry_ts > mid_t).sum()) if n else 0},
           "middle": str(pd.Timestamp(mid_t, unit="s", tz="UTC"))}
    if n:
        out.update({"win_rate_pct": round(float((tr.pnl > 0).mean() * 100), 1),
                    "avg_pnl_pct_per_trade": round(float(tr.pnl_pct.mean()), 4), "avg_r": round(float(tr.r.mean()), 4),
                    "capped_share_pct": round(float(tr.capped.mean() * 100), 1),
                    "avg_leverage": round(float(tr.lev.mean()), 2),
                    "longs": int((tr.dir == "LONG").sum()), "shorts": int((tr.dir == "SHORT").sum()),
                    "exits": {k: int(v) for k, v in tr.exit.value_counts().items()}})
    return out, tr


def by_regime(tr):
    out = {}
    if not len(tr):
        return out
    side = np.where(tr.regime.isin(TREND_LABELS), "trend", np.where(tr.regime.isin(RANGE_LABELS), "range", "no_label"))
    for k in ("range", "trend", "no_label"):
        t = tr[side == k]
        if len(t):
            out[k] = {"trades": int(len(t)), "avg_pnl_pct_per_trade": round(float(t.pnl_pct.mean()), 4),
                      "avg_r": round(float(t.r.mean()), 4), "win_rate_pct": round(float((t.pnl > 0).mean() * 100), 1),
                      "sum_pnl_pct": round(float(t.pnl_pct.sum()), 2)}
    for k in sorted(set(tr.regime.dropna())):
        t = tr[tr.regime == k]
        out["label_" + k] = {"trades": int(len(t)), "avg_r": round(float(t.r.mean()), 4)}
    return out


def regime_share(P):
    r = P["reg15"][(P["reg15"].index >= T0)]
    n = len(r)
    vc = r.value_counts(dropna=False)
    lab = {str(k): round(float(v) / n * 100, 2) for k, v in vc.items()}
    return {"labels_pct": lab, "range_pct": round(float(r.isin(RANGE_LABELS).mean() * 100), 2),
            "trend_pct": round(float(r.isin(TREND_LABELS).mean() * 100), 2),
            "strict_RANGE_pct": round(float((r == "RANGE").mean() * 100), 2),
            "no_label_pct": round(float(r.isna().mean() * 100), 2)}


def grade(r):
    g = {"1_gain_above_0": r["gain_pct"] > 0,
         "2_both_halves_above_0": r["h1"]["gain_pct"] > 0 and r["h2"]["gain_pct"] > 0,
         "3_gain_at_2.2x_costs_above_0": r["gain_at_2.2x_costs_pct"] > 0,
         "4_beats_90pct_of_placebo": r["placebo"]["beats_pct"] >= 90.0}
    return g, all(g.values())


def run_pair(asset, path, log):
    t0 = time.time()
    P = prepare(asset, path)
    tc = P["tc"]
    res = {"bars_15m": int(len(P["df"])), "first_bar": str(P["df"].index[0]), "last_bar": str(P["df"].index[-1]),
           "window": [str(pd.Timestamp(tc[P["s0"]], unit="s", tz="UTC")), str(pd.Timestamp(tc[-1], unit="s", tz="UTC"))],
           "regime_share": regime_share(P),
           "signals_4h_in_window": {"long": int((P["sig"][np.asarray(P["c4s"]) >= T0.timestamp()] == 1).sum()),
                                    "short": int((P["sig"][np.asarray(P["c4s"]) >= T0.timestamp()] == -1).sum())},
           "buy_and_hold_pct": round((P["cl"][-1] / P["cl"][P["s0"] - 1] - 1) * 100, 2), "variants": {}}
    rng = np.random.default_rng(SEED)
    offs = rng.integers(MIN_SHIFT, len(P["sig"]) - MIN_SHIFT, size=DRAWS)
    frames = {}
    for v, (gate, rexit) in VARIANTS.items():
        nav, trades = simulate(P, P["sig"], gate, rexit, COST, keep=True)
        r, tr = read_book(P, nav, trades)
        frames[v] = tr
        nav2, _ = simulate(P, P["sig"], gate, rexit, COST * COST_X)
        r["gain_at_2.2x_costs_pct"] = round((nav2[-1] / CAPITAL - 1) * 100, 2)
        if v in GRADED:
            d = np.array([(simulate(P, np.roll(P["sig"], int(o)), gate, rexit, COST)[0][-1] / CAPITAL - 1) * 100
                          for o in offs])
            r["placebo"] = {"draws": DRAWS, "median_gain_pct": round(float(np.median(d)), 2),
                            "p10_gain_pct": round(float(np.percentile(d, 10)), 2),
                            "p90_gain_pct": round(float(np.percentile(d, 90)), 2),
                            "beats_pct": round(float((d < r["gain_pct"]).mean() * 100), 1)}
            r["above_hold"] = r["gain_pct"] > res["buy_and_hold_pct"]
            if asset in PAIRS:
                r["grade"], r["passes"] = grade(r)
        if v == "A_always_on":
            r["by_regime_at_entry"] = by_regime(tr)
        res["variants"][v] = r
        if len(tr):
            o = tr.copy()
            for c in ("entry_ts", "exit_ts"):
                o[c] = pd.to_datetime(o[c], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M")
            o.to_csv(os.path.join(OUT, "trades_%s_%s.csv" % (asset, v)), index=False, float_format="%.6g")
    a, b = frames["A_always_on"], frames["B_range_only"]
    same = len(set(zip(a.entry_ts, a.exit_ts)) & set(zip(b.entry_ts, b.exit_ts))) if len(a) and len(b) else 0
    res["a_trades_changed_by_b_pct"] = round((1 - same / max(len(a), 1)) * 100, 2)
    A, B = res["variants"]["A_always_on"], res["variants"]["B_range_only"]
    log("%s: A %+.2f%% / %.2f%% / %d (halves %+.2f, %+.2f; x2.2 %+.2f; placebo %.0f%%) | B %+.2f%% / %.2f%% / %d "
        "(halves %+.2f, %+.2f; x2.2 %+.2f; placebo %.0f%%) | range %.1f%% of time | hold %+.2f%% | %.0fs"
        % (asset, A["gain_pct"], A["worst_fall_pct"], A["trades"], A["h1"]["gain_pct"], A["h2"]["gain_pct"],
           A["gain_at_2.2x_costs_pct"], A["placebo"]["beats_pct"], B["gain_pct"], B["worst_fall_pct"], B["trades"],
           B["h1"]["gain_pct"], B["h2"]["gain_pct"], B["gain_at_2.2x_costs_pct"], B["placebo"]["beats_pct"],
           res["regime_share"]["range_pct"], res["buy_and_hold_pct"], time.time() - t0))
    return res


# =====================================================================================
# the port against the bot's own code (functions lifted from the file by name; the file is never run or imported)
# =====================================================================================
def _lift(path, names, consts=()):
    src = open(path, encoding="utf-8").read()
    ns = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            exec(compile(ast.Module([node], []), path, "exec"), ns)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", None) in consts:
            ns[node.targets[0].id] = ast.literal_eval(node.value)
    return ns


def check(log=print, asset="EURUSD", n=400):
    out = {"bot_trade_sample": "none found locally (eth-signal-bot/research/local/r5_trio_pendulum holds the audit's "
                               "scripts and notes; the bot's fills live on its box, which this study does not read)"}
    P = prepare(asset, os.path.join(BARS_DIR, "%s_15m.csv" % asset.lower()))
    tb = _lift(os.path.join(BOT_DIR, "trio_book.py"), ("stoch_k", "atr", "pendulum_signal", "levels"),
               ("RISK_FRAC", "MAX_LEV", "COOLDOWN_H", "PEND_TIME_STOP_BARS", "CAPITAL"))
    mine = {"RISK_FRAC": RISK_FRAC, "MAX_LEV": MAX_LEV, "COOLDOWN_H": COOLDOWN_H,
            "PEND_TIME_STOP_BARS": PEND_TIME_STOP_BARS, "CAPITAL": CAPITAL}
    out["constants_equal"] = all(tb[k] == v for k, v in mine.items())
    rng = np.random.default_rng(1)
    b4 = P["b4"]
    idx = sorted(set(rng.integers(B4_LIMIT, len(b4), size=n).tolist())
                 | set(np.where(P["sig"] != 0)[0][-100:].tolist()))
    bad_sig = bad_atr = bad_lv = nsig = 0
    for i in idx:
        w = b4[i + 1 - B4_LIMIT:i + 1]
        s = tb["pendulum_signal"](tb["stoch_k"]([b[4] for b in w]))
        code = 0 if s is None else (1 if s[0] == "LONG" else -1)
        a = tb["atr"](w)
        bad_sig += code != int(P["sig"][i])
        bad_atr += abs(a - P["atr"][i]) > 1e-12
        if s:
            nsig += 1
            lv, me = tb["levels"](s[0], w[-1][4], a, s[1]), levels(s[0], w[-1][4], P["atr"][i], s[1])
            bad_lv += lv != me
    out["signal_check"] = {"bars_4h_compared": len(idx), "with_a_signal": nsig, "signal_mismatches": int(bad_sig),
                           "atr_mismatches": int(bad_atr), "levels_mismatches": int(bad_lv)}
    # ---- Mind 15's regime_daily against the bot's own classifier (regime.py::_label_at), on this pair's daily bars
    rg = _lift(os.path.join(BOT_DIR, "regime.py"), (), ("ER_TREND", "ER_RANGE", "ER_N", "MOM_RET", "ATR_EXPAND"))
    src = open(os.path.join(BOT_DIR, "regime.py"), encoding="utf-8").read()
    for node in ast.parse(src).body:                                  # in file order: defaults read the constants
        if isinstance(node, ast.FunctionDef) and node.name in ("_ema", "_atr", "_er", "_label_at"):
            exec(compile(ast.Module([node], []), "regime.py", "exec"), rg)
    d1 = P["d1"]
    bars = list(zip(P["dcs"], d1["high"].tolist(), d1["low"].tolist(), d1["close"].tolist()))
    di = sorted(set(rng.integers(215, len(bars), size=300).tolist()))
    diff = [(str(d1.index[i].date()), rg["_label_at"](bars[max(0, i - 319):i + 1])["label"], P["labs"][i])
            for i in di if rg["_label_at"](bars[max(0, i - 319):i + 1])["label"] != P["labs"][i]]
    out["regime_check"] = {"daily_bars_compared": len(di), "label_mismatches": len(diff), "examples": diff[:5],
                           "note": "the bot classifies on its last 320 daily bars (regime.daily's fetch)"}
    # ---- the hourly join against data.htf_on_15 (rows that end an hour)
    df = P["df"]
    ends = df.index[(df.index.minute == 45)]
    mine_lab = join_closed(P["lab_d"], data.PERIOD["1D"], ends + pd.Timedelta(minutes=15))
    eng = P["reg15"].reindex(ends)
    a_ = pd.Series(mine_lab.values, dtype=object).fillna("-")
    b_ = pd.Series(eng.values, dtype=object).fillna("-")
    out["join_check"] = {"rows": int(len(ends)), "mismatches": int((a_ != b_).sum())}
    log(json.dumps(out, indent=1))
    return out


# =====================================================================================
def primary(pairs):
    rows, higher_gain, higher_avg, no_room = {}, 0, 0, []
    for a, r in pairs.items():
        A, B = r["variants"]["A_always_on"], r["variants"]["B_range_only"]
        g = B["gain_pct"] > A["gain_pct"]
        av = B.get("avg_pnl_pct_per_trade", 0.0) > A.get("avg_pnl_pct_per_trade", 0.0)
        higher_gain += g
        higher_avg += av
        if r["a_trades_changed_by_b_pct"] < 5.0:
            no_room.append(a)
        rows[a] = {"A_gain_pct": A["gain_pct"], "B_gain_pct": B["gain_pct"], "B_gain_higher": bool(g),
                   "A_avg_pct_per_trade": A.get("avg_pnl_pct_per_trade"), "B_avg_pct_per_trade": B.get("avg_pnl_pct_per_trade"),
                   "B_avg_higher": bool(av), "a_trades_changed_by_b_pct": r["a_trades_changed_by_b_pct"]}
    verdict = ("range-only beat always-on" if higher_gain == 6 and higher_avg >= 5 else
               "leaning, not told apart from luck" if higher_gain == 5 else "range-only did not beat always-on")
    return {"pairs": rows, "B_gain_higher_on": int(higher_gain), "B_avg_higher_on": int(higher_avg),
            "no_room_pairs": no_room, "verdict": verdict}


def write_report(res):
    L = ["# H170: PENDULUM on the six FX majors, always-on and range-only (history)", "",
         "The AI Trading bot's PENDULUM rule (trio_book.py), copied as written; Mind 15's daily `regime` for the gate. "
         "Window %s to %s. $10,000 per pair; the bot's sizing (20%% of equity at risk, notional capped at 3x); cost "
         "0.0001 a side. Registered in research/HYPOTHESES.md (H170) before any number. 12 graded readings "
         "(2 variants x 6 pairs)." % (res["window"][0][:10], res["window"][1][:10]), ""]
    for v, title in (("A_always_on", "A. Always-on (graded)"), ("B_range_only", "B. Range-only (graded)")):
        L += ["## " + title, "",
              "| Pair | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats placebo | Hold % | Passes |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for a, r in list(res["pairs"].items()) + [(k + " (reference)", x) for k, x in res["reference"].items()]:
            x = r["variants"][v]
            L.append("| %s | %+.2f | %.2f | %d | %+.2f | %+.2f | %+.2f | %.0f%% | %+.2f | %s |" % (
                a, x["gain_pct"], x["worst_fall_pct"], x["trades"], x["h1"]["gain_pct"], x["h2"]["gain_pct"],
                x["gain_at_2.2x_costs_pct"], x["placebo"]["beats_pct"], r["buy_and_hold_pct"],
                ("yes" if x["passes"] else "no") if "passes" in x else "-"))
        L.append("")
    L += ["## Time in each regime (share of 15m rows in the window, last closed daily bar)", "",
          "| Pair | Range % (RANGE + TRANSITION) | Trend % (TREND_* + MOMENTUM_*) | RANGE label only % | TRANSITION % | TREND_UP % | TREND_DOWN % | MOMENTUM_* % |",
          "|---|---|---|---|---|---|---|---|"]
    for a, r in list(res["pairs"].items()) + [(k + " (reference)", x) for k, x in res["reference"].items()]:
        s, lab = r["regime_share"], r["regime_share"]["labels_pct"]
        L.append("| %s | %.1f | %.1f | %.1f | %.1f | %.1f | %.1f | %.1f |" % (
            a, s["range_pct"], s["trend_pct"], s["strict_RANGE_pct"], lab.get("TRANSITION", 0.0), lab.get("TREND_UP", 0.0),
            lab.get("TREND_DOWN", 0.0), lab.get("MOMENTUM_UP", 0.0) + lab.get("MOMENTUM_DOWN", 0.0)))
    p = res["primary"]
    L += ["", "## Primary question: does range-only beat always-on?", "",
          "**%s.** B's gain is higher on %d of 6 pairs; B's average result per trade is higher on %d of 6.%s" % (
              p["verdict"].capitalize(), p["B_gain_higher_on"], p["B_avg_higher_on"],
              (" No room (B changes under 5%% of A's trades): %s." % ", ".join(p["no_room_pairs"])) if p["no_room_pairs"] else ""),
          "", "| Pair | A gain % | B gain % | A avg % per trade | B avg % per trade | A's trades B changes % |",
          "|---|---|---|---|---|---|"]
    for a, x in p["pairs"].items():
        L.append("| %s | %+.2f | %+.2f | %+.4f | %+.4f | %.1f |" % (
            a, x["A_gain_pct"], x["B_gain_pct"], x["A_avg_pct_per_trade"], x["B_avg_pct_per_trade"],
            x["a_trades_changed_by_b_pct"]))
    L += ["", "## A's trades by the regime at entry (reported only)", "",
          "| Pair | Range: trades | Range: avg R | Range: win % | Trend: trades | Trend: avg R | Trend: win % |",
          "|---|---|---|---|---|---|---|"]
    for a, r in list(res["pairs"].items()) + [(k + " (reference)", x) for k, x in res["reference"].items()]:
        br = r["variants"]["A_always_on"].get("by_regime_at_entry", {})
        g, t = br.get("range", {}), br.get("trend", {})
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            a, g.get("trades", 0), "%+.3f" % g["avg_r"] if g else "-", "%.1f" % g["win_rate_pct"] if g else "-",
            t.get("trades", 0), "%+.3f" % t["avg_r"] if t else "-", "%.1f" % t["win_rate_pct"] if t else "-"))
    L += ["", "## The bot's exact books (reported only, not graded)", "",
          "PENDULUM-strict: gate on the label RANGE exactly, exit after 2 daily bars not RANGE (the bot's PENDULUM). "
          "BASELINE-strict: no gate, the same exit (the bot's control).", "",
          "| Pair | PENDULUM-strict gain % | worst fall % | trades | at 2.2x % | BASELINE-strict gain % | worst fall % | trades | at 2.2x % |",
          "|---|---|---|---|---|---|---|---|---|"]
    for a, r in list(res["pairs"].items()) + [(k + " (reference)", x) for k, x in res["reference"].items()]:
        s, b = r["variants"]["bot_pendulum_strict"], r["variants"]["bot_baseline_strict"]
        L.append("| %s | %+.2f | %.2f | %d | %+.2f | %+.2f | %.2f | %d | %+.2f |" % (
            a, s["gain_pct"], s["worst_fall_pct"], s["trades"], s["gain_at_2.2x_costs_pct"],
            b["gain_pct"], b["worst_fall_pct"], b["trades"], b["gain_at_2.2x_costs_pct"]))
    L += ["", "## Trades, sizing and exits (variant A; reported only)", "",
          "| Pair | Win % | Avg R | Avg % per trade | Avg leverage | Capped at 3x % | Exits |", "|---|---|---|---|---|---|---|"]
    for a, r in list(res["pairs"].items()) + [(k + " (reference)", x) for k, x in res["reference"].items()]:
        x = r["variants"]["A_always_on"]
        L.append("| %s | %.1f | %+.3f | %+.4f | %.2f | %.1f | %s |" % (
            a, x["win_rate_pct"], x["avg_r"], x["avg_pnl_pct_per_trade"], x["avg_leverage"], x["capped_share_pct"],
            ", ".join("%s %d" % kv for kv in sorted(x["exits"].items()))))
    c = res["port_check"]
    L += ["", "## How faithful the port is", "",
          "- The four rule functions (`stoch_k`, `atr`, `pendulum_signal`, `levels`) are copied from trio_book.py. Lifted "
          "from the bot's file by name and run on %s's 4H bars: %d bars compared (%d with a signal), %d signal mismatches, "
          "%d ATR mismatches, %d level mismatches. Constants equal: %s." % (
              c["asset"], c["signal_check"]["bars_4h_compared"], c["signal_check"]["with_a_signal"],
              c["signal_check"]["signal_mismatches"], c["signal_check"]["atr_mismatches"],
              c["signal_check"]["levels_mismatches"], c["constants_equal"]),
          "- Mind 15's `regime_daily` against the bot's own classifier (`regime.py::_label_at`) on %d daily bars: %d "
          "label mismatches." % (c["regime_check"]["daily_bars_compared"], c["regime_check"]["label_mismatches"]),
          "- The hourly join against `data.htf_on_15`: %d mismatches in %d rows." % (
              c["join_check"]["mismatches"], c["join_check"]["rows"]),
          "- The bot's own PENDULUM trades: %s. So no trade-by-trade comparison with the bot's record was possible." % c["bot_trade_sample"],
          "- Different from the bot by necessity: FX bars instead of Binance's (4H and daily bars cut on UTC from 15m bars, "
          "so a week's first and last bars are short and Sunday is a short daily bar, as in the engine); one pair per "
          "$10,000 book (no three-open limit); cost 0.0001 instead of 0.0010; the regime read from Mind 15's code; stops "
          "and targets are filled at their level, as the bot's paper book does (no gap slippage).", "",
          "History can reject, never prove. Nothing here reaches a book, the page, the signals, the vault or any member."]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


def cmd_run():
    os.makedirs(OUT, exist_ok=True)

    def log(m):
        print(time.strftime("%H:%M:%S ", time.gmtime()) + m, flush=True)
    res = {"hypothesis": "H170", "run_utc": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
           "cost_per_side": COST, "cost_x": COST_X, "sizing": {"risk_frac": RISK_FRAC, "max_lev": MAX_LEV},
           "placebo": {"draws": DRAWS, "seed": SEED, "min_shift_4h_bars": MIN_SHIFT}}
    pc = check(log=lambda m: None)
    pc["asset"] = "EURUSD"
    res["port_check"] = pc
    log("port check: %s" % json.dumps({k: v for k, v in pc.items() if k != "bot_trade_sample"}))
    res["pairs"] = {p: run_pair(p, os.path.join(BARS_DIR, "%s_15m.csv" % p.lower()), log) for p in PAIRS}
    res["reference"] = {REF: run_pair(REF, REF_PATH, log)}
    res["window"] = res["pairs"]["EURUSD"]["window"]
    res["primary"] = primary(res["pairs"])
    res["passes"] = {v: [p for p, r in res["pairs"].items() if r["variants"][v]["passes"]] for v in GRADED}
    log("primary: %s" % json.dumps(res["primary"]))
    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, default=str)
    write_report(res)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "check":
        check()
    elif cmd == "run":
        cmd_run()
    else:
        sys.exit(__doc__)
