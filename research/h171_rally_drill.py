# -*- coding: utf-8 -*-
"""H171: rally fire drill. What a sudden strong rise has cost the live books on all eight markets together (history).
Registered in research/HYPOTHESES.md (H171) before any number was computed. Descriptive, no verdict. Research only: it
changes no engine file, no config and nothing under the main checkout's data/.

    py -3 -X utf8 research/h171_rally_drill.py prep GROUP    # heavy, one group at a time: crypto metals fx index energy
    py -3 -X utf8 research/h171_rally_drill.py read          # the episodes, the measures, results.json and report.md
    py -3 -X utf8 research/h171_rally_drill.py extra         # NOT registered: the same on the 12 Dec server bars

H171_DATA   the data folder read by the engine (default: data/ beside this file's repo; a private copy of the main one)
H171_WORK   where the private caches go (books per group, crypto's evidence store and fits; large, never in git)
H171_SRC    the main checkout's data folder, only hashed for results.json
"""
import bisect
import glob
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("ENGINE15_ESTATE", r"C:\Ai Dataset\eth-signal-bot")       # a worktree has no sibling estate folder
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

from engine15 import config  # noqa: E402

if os.environ.get("H171_DATA"):
    config.DATA_DIR = os.environ["H171_DATA"]               # before any module takes its own copy of the name
DATA = config.DATA_DIR

import h166_fx_majors as h166  # noqa: E402  (period: gain, worst fall, trades as H166 and H169 read them)
from engine15 import backtest, data, labels, leanprep, livefeeds, shadows  # noqa: E402
from engine15.config import CFG, voting_for  # noqa: E402

OUT = os.path.join(ROOT, "research", "out", "h171_rally_drill")
WORK = os.environ.get("H171_WORK", os.path.join(OUT, "cache"))
SRC = os.environ.get("H171_SRC", r"C:\Ai Dataset\engine-15m\data")
GROUPS = dict((g, list(a)) for g, a in CFG["universes"])
MARKETS = [a for g in GROUPS for a in GROUPS[g]]
SETUPS = {"BTCUSDT": "b_trail_setups", "ETHUSDT": "b_trail_setups"}           # every other market: b_targets
KINDS = ("setups", "b_trail")
SHORT = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "XAUUSD": "gold", "XAGUSD": "silver", "USDJPY": "JPY", "SPX": "S&P", "WTI": "WTI", "BRENT": "Brent"}
DAY = 86400000
BAR = 900000
MIN_PRIOR = 365 * DAY
REF = {"b_trail": (-61.36, 1537), "b_targets": (-4.23, 720)}                  # H169's USDJPY rows
SPEEDS = {"swing": dict(win=7, cap=30, pct=99.0), "sudden": dict(win=1, cap=7, pct=99.0),
          "milder": dict(win=7, cap=30, pct=97.5)}


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def book_name(kind, m):
    return "b_trail" if kind == "b_trail" else SETUPS.get(m, "b_targets")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


# ------------------------------------------------------------------ the replay
def cmd_prep(group):
    os.makedirs(WORK, exist_ok=True)
    assets = GROUPS[group]
    bars = dict((a, data.load(a)) for a in assets)
    end = min(df.index[-1] for df in bars.values())
    bars = dict((a, df[df.index <= end]) for a, df in bars.items())
    real_live = os.environ.get("H171_LIVE") == "1"                            # the extra look only
    funding = dict((a, data.load_funding(a) if group == "crypto" else None) for a in assets)
    lv = dict((a, livefeeds.load_live(a) if real_live else pd.DataFrame(columns=livefeeds.LIVE_RAW)) for a in assets)
    cfg = dict(CFG, assets=tuple(assets), voting=voting_for(group))
    if group in CFG.get("group_horizon", {}):
        cfg["horizon"] = CFG["group_horizon"][group]
    t0 = time.time()
    if group == "crypto":
        prep = leanprep.prepare_live(cfg, bars, funding, lv, group, log=say, root=os.path.join(WORK, "store"))
        assert prep["cfg"]["centred_prior"] is True
    else:
        prep = backtest.prepare(cfg=cfg, bars=bars, funding=funding, live=lv, log=say)
    say("prepared %s in %.0f s" % (group, time.time() - t0))
    times, lo, hi = prep["times"], int(prep["birth_idx"]), len(prep["times"])
    tms = np.asarray(data.to_ms(times), dtype=np.int64)
    meta = {"group": group, "version": CFG["version"], "horizon": prep["cfg"]["horizon"], "voting": list(cfg["voting"]),
            "centred": bool(prep["cfg"].get("centred_prior")), "seconds": round(time.time() - t0),
            "last": str(times[-1]), "birth": str(times[lo]), "markets": {}}
    for a in assets:
        aux = shadows.aux_from_ev(prep["ev"][a], prep["px"][a])
        od = prep["odds"][a]
        first = int(np.argmax(np.isfinite(od[:, 0])))
        keep = {"tms": tms, "close": prep["px"][a]["close"], "lead": od[:, labels.UP] - od[:, labels.DOWN]}
        mm = {"first_odds": str(times[first]), "first_idx": first, "lo": lo, "books": {}}
        for kind in KINDS:
            name = book_name(kind, a)
            b = shadows.run_challenger(name, prep, a, lo, hi, aux=aux)
            p = h166.period(b, times, lo, hi, lo)
            acfg = shadows.asset_cfg(a, dict(prep["cfg"]))
            mm["books"][kind] = {"book": name, "rule": shadows.CHALLENGERS[name]["rule"],
                                 "settings": dict((k, acfg.get(k)) for k in ("cost_side", "leverage_cap", "fill_delay_bars", "early_fill")),
                                 "gain_pct": p["gain_pct"], "worst_fall_pct": p["worst_fall_pct"], "trades": p["trades"],
                                 "rows": p["rows"], "win_rate_pct": p["win_rate_pct"], "open_at_end": b["state"]}
            keep["eq_" + kind] = b["equity"]
            b["trades"].to_csv(os.path.join(WORK, "trades_%s_%s.csv" % (kind, a)), index=False)
            say("%s %s (%s): gain %.2f%%, worst fall %.2f%%, %d trades" % (a, kind, name, p["gain_pct"], p["worst_fall_pct"], p["trades"]))
        np.savez_compressed(os.path.join(WORK, "book_%s.npz" % a), **keep)
        meta["markets"][a] = mm
    with open(os.path.join(WORK, "meta_%s.json" % group), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, default=str)
    say("done", group)



# ------------------------------------------------------------------ the rallies (bars only; side +1 = rallies, -1 = the mirror)
def plain_move(tms, c, win_ms, side):
    """Per bar: the close over the lowest close of the trailing window, minus 1 (side -1: the fall from its highest close)."""
    s = pd.Series(c, index=pd.DatetimeIndex(pd.to_datetime(tms, unit="ms", utc=True)))
    w = pd.Timedelta(milliseconds=int(win_ms))
    r = s.rolling(w, closed="both")
    return (c / r.min().values - 1.0) if side > 0 else (1.0 - c / r.max().values)


def prior_pct(x, tms, pct, min_ms):
    """Per bar: np.percentile(x[:i], pct) of the bars BEFORE it, NaN until min_ms of bars exist (two heaps, exact)."""
    import heapq
    top, rest, n = [], [], 0                                    # top: the values from rank floor(h) up (min-heap)
    out = np.full(len(x), np.nan)
    q = pct / 100.0
    for i in range(len(x)):
        if n and tms[i] - tms[0] >= min_ms:
            h = q * (n - 1)
            a = top[0]
            b = min(top[1:3]) if len(top) > 1 else a
            out[i] = a + (b - a) * (h - int(h))
        v = float(x[i])
        n += 1
        want = n - int(q * (n - 1))
        heapq.heappush(rest, -heapq.heappushpop(top, v)) if top else heapq.heappush(rest, -v)
        while len(top) < want:
            heapq.heappush(top, -heapq.heappop(rest))
    return out


def episodes(tms, c, start, win_ms, cap_ms, move, X, side):
    """The registered episodes from bar `start` on. X: one number, or one value per bar (the no-hindsight alarm).
    -> [{S, T, E, F, x}] bar numbers; F = the bar that ended the episode (the next one is looked for after it)."""
    n = len(c)
    xs = np.full(n, float(X)) if np.isscalar(X) else X
    with np.errstate(invalid="ignore"):
        cand = np.flatnonzero(move >= xs)                        # the window is never longer than the plain one
    floor, out, p = start, [], int(np.searchsorted(cand, start))
    while p < len(cand):
        t = int(cand[p])
        a = max(int(np.searchsorted(tms, tms[t] - win_ms)), floor)
        seg = c[a:t + 1]
        s = a + int(np.argmin(seg) if side > 0 else np.argmax(seg))
        mv = (c[t] / c[s] - 1.0) if side > 0 else (1.0 - c[t] / c[s])
        x = float(xs[t])
        if not (mv >= x and mv > 0):
            p += 1
            continue
        last = min(int(np.searchsorted(tms, tms[s] + cap_ms, side="right")) - 1, n - 1)   # 30 (7) calendar days after S
        z = c[s:last + 1]
        if side > 0:
            back = np.flatnonzero(z <= np.maximum.accumulate(z) * (1.0 - x / 2.0))
        else:
            back = np.flatnonzero(z >= np.minimum.accumulate(z) * (1.0 + x / 2.0))
        back = back[back > t - s]
        f = s + int(back[0]) if len(back) else max(last, t)
        e = t + int(np.argmax(c[t:f + 1]) if side > 0 else np.argmin(c[t:f + 1]))
        out.append({"S": s, "T": t, "E": e, "F": f, "x": x, "ended": "turned" if len(back) else ("data end" if last == n - 1 else "cap")})
        floor = f
        p = int(np.searchsorted(cand, f, side="right"))
    return out


# ------------------------------------------------------------------ the books
def load_market(m, work):
    z = np.load(os.path.join(work, "book_%s.npz" % m))
    g = [g for g in GROUPS if m in GROUPS[g]][0]
    meta = json.load(open(os.path.join(work, "meta_%s.json" % g), encoding="utf-8"))["markets"][m]
    return {"m": m, "tms": z["tms"], "c": z["close"].astype(float), "lead": z["lead"], "lo": meta["lo"],
            "first": meta["first_idx"], "meta": meta, "work": work}


def load_book(D, kind):
    """Marked equity, the side held at each close, and the open trade's entry equity and money at risk per bar."""
    z = np.load(os.path.join(D["work"], "book_%s.npz" % D["m"]))
    eq = z["eq_" + kind].astype(float)
    tr = pd.read_csv(os.path.join(D["work"], "trades_%s_%s.csv" % (kind, D["m"])))
    mb = D["meta"]["books"][kind]
    early = bool(mb["rule"].get("early")) and bool(mb["settings"]["early_fill"])
    n = len(eq)
    pos, base, risk = np.zeros(n, np.int8), np.full(n, np.nan), np.full(n, np.nan)
    rows = [(int(r.i_in), int(r.i_out), int(r.side), r.equity - r.pnl_usd, r.risk_usd, r.why_in) for r in tr.itertuples()]
    st = mb["open_at_end"]
    if st["pos"]:
        rk = st["qty0"] * abs(st["entry"] - st["stop0"]) if st["stop0"] is not None else np.nan
        rows.append((int(st["i_in"]), n, int(st["pos"]), st["eq"] - (st["part"] or {"pnl": 0.0})["pnl"], rk, st["why_in"]))
    for i0, i1, side, b, rk, why in rows:
        a = i0 - 1 if early and why in ("ENTER", "FORCED") else i0  # v5.2.9: booked at the close before bar i_in
        pos[a:i1], base[a:i1], risk[a:i1] = side, b, rk
    return {"eq": eq, "pos": pos, "base": base, "risk": risk, "tr": tr, "lo": D["lo"]}


def at_or_before(tms, t):
    return int(np.searchsorted(tms, t, side="right")) - 1


def back_change(D, B, i, days):
    """The book's marked equity change over the `days` calendar days before bar i: (percent, dollars) or NaN."""
    j = at_or_before(D["tms"], D["tms"][i] - days * DAY)
    if j < B["lo"]:
        return np.nan, np.nan
    return (B["eq"][i] / B["eq"][j] - 1) * 100, B["eq"][i] - B["eq"][j]


def hours_to(D, B, i, ok):
    k = np.flatnonzero(ok[i:])
    return float(D["tms"][i + k[0]] - D["tms"][i]) / 3600000.0 if len(k) else np.nan


def measure(D, B, e, side, mid):
    """The registered per-episode measures; `adv` = the side a move of this kind hurts (a rally: short, a fall: long)."""
    tms, c, eq, pos, tr = D["tms"], D["c"], B["eq"], B["pos"], B["tr"]
    S, T, E = e["S"], e["T"], e["E"]
    adv = -side
    r = {"market": D["m"], "S": S, "T": T, "E": E, "t_S": int(tms[S]), "t_T": int(tms[T]), "t_E": int(tms[E]), "x": e["x"], "ended": e["ended"],
         "half": 1 if tms[S] < mid else 2, "days": (tms[E] - tms[S]) / DAY,
         "move_SE": (c[E] / c[S] - 1) * 100, "move_ST": (c[T] / c[S] - 1) * 100, "move_TE": (c[E] / c[T] - 1) * 100,
         "pos_S": int(pos[S]), "pos_T": int(pos[T]), "adv_S": bool(pos[S] == adv), "adv_T": bool(pos[T] == adv)}
    if pos[S] != 0:
        usd = eq[S] - B["base"][S]
        r["open_pct"], r["open_r"] = usd / eq[S] * 100, (usd / B["risk"][S] if B["risk"][S] > 0 else np.nan)
    r["prof30_pct"], usd30 = back_change(D, B, S, 30)
    r["prof7_pct"], _ = back_change(D, B, S, 7)
    low = min(0.0, float(eq[S:E + 1].min() - eq[S]))
    r["chg"], r["low"] = (eq[E] / eq[S] - 1) * 100, low / eq[S] * 100
    r["chg_T"], r["low_T"] = (eq[E] / eq[T] - 1) * 100, min(0.0, (eq[T:E + 1].min() / eq[T] - 1) * 100)
    cl = tr[(tr.i_out > S) & (tr.i_out <= E)]
    r["closed"], r["sum_r"] = int(len(cl)), float(cl.r_mult.sum())
    r["stops"] = int(cl.why_out.str.contains("STOP").sum())                    # STOP or STOP_BE (the entry stop, or break-even)
    r["full_stops"] = int((cl.why_out == "STOP").sum())
    r["trail_outs"] = int((cl.why_out == "TRAIL").sum())
    r["new_adv"] = int(((tr.i_in > S) & (tr.i_in <= E) & (tr.side == adv)).sum())
    r["new_with"] = int(((tr.i_in > S) & (tr.i_in <= E) & (tr.side == side)).sum())
    r["gave_back"] = (-low / usd30) if usd30 == usd30 and usd30 > 0 else np.nan
    if pos[S] == adv:
        r["h_S_off"], r["h_S_turn"] = hours_to(D, B, S, pos != adv), hours_to(D, B, S, pos == side)
        r["never_left"] = bool(np.all(pos[S:E + 1] == adv))
    if pos[T] == adv:
        r["h_T_off"], r["h_T_turn"] = hours_to(D, B, T, pos != adv), hours_to(D, B, T, pos == side)
        z = at_or_before(tms, tms[T] + DAY)
        r["off_24h"] = bool(np.any(pos[T:z + 1] != adv))
    j = at_or_before(tms, tms[S] - 30 * DAY)
    m30 = (c[S] / c[j] - 1) * 100 if j >= 0 else np.nan
    r["mkt30_before"] = m30
    r["after_move"] = bool(pos[S] == adv and m30 == m30 and m30 * side < 0)   # rallies: after a 30-day fall and short at S
    return r


def med(x):
    x = pd.Series(x, dtype=float).dropna()
    return round(float(x.median()), 2) if len(x) else None


def share(x):
    x = pd.Series(x).dropna()
    return round(float(x.astype(float).mean()) * 100, 1) if len(x) else None


def summary(R):
    """One line of the tables for a set of episodes (a DataFrame of measure() rows)."""
    if not len(R):
        return {"n": 0}
    A, AT = R[R.adv_S], R[R.adv_T]
    gb = A.gave_back.dropna() if "gave_back" in A else pd.Series(dtype=float)
    out = {"n": int(len(R)), "adv_S": int(len(A)), "flat_S": int((R.pos_S == 0).sum()), "adv_T": int(len(AT)), "flat_T": int((R.pos_T == 0).sum()),
           "move_med": med(R.move_SE), "days_med": med(R.days),
           "all_chg_med": med(R.chg), "all_chg_mean": round(float(R.chg.mean()), 2), "all_low_med": med(R.low),
           "adv_chg_med": med(A.chg), "adv_chg_mean": round(float(A.chg.mean()), 2) if len(A) else None,
           "adv_chg_worst": round(float(A.chg.min()), 2) if len(A) else None,
           "adv_low_med": med(A.low), "adv_low_worst": round(float(A.low.min()), 2) if len(A) else None,
           "adv_S_to_T_med": med(((1 + A.chg / 100) / (1 + A.chg_T / 100) - 1) * 100), "adv_T_to_E_med": med(A.chg_T),
           "adv_lost_share": share(A.chg < 0), "adv_chg_T_med": med(AT.chg_T), "adv_low_T_med": med(AT.low_T),
           "open_r_med": med(A.open_r) if "open_r" in A else None, "open_pct_med": med(A.open_pct) if "open_pct" in A else None,
           "prof30_med": med(A.prof30_pct), "prof7_med": med(A.prof7_pct),
           "closed_mean": round(float(A.closed.mean()), 1) if len(A) else None, "sum_r_mean": round(float(A.sum_r.mean()), 2) if len(A) else None,
           "full_stops_mean": round(float(A.full_stops.mean()), 2) if len(A) else None, "trail_outs_mean": round(float(A.trail_outs.mean()), 2) if len(A) else None,
           "new_adv_mean": round(float(A.new_adv.mean()), 2) if len(A) else None, "new_adv_share": share(A.new_adv > 0),
           "gave_n": int(len(gb)), "gave_half_share": share(gb >= 0.5), "gave_all_share": share(gb >= 1.0), "gave_med": med(gb),
           "h_S_off_med": med(A.h_S_off) if "h_S_off" in A else None, "h_S_turn_med": med(A.h_S_turn) if "h_S_turn" in A else None,
           "h_T_off_med": med(AT.h_T_off) if "h_T_off" in AT else None, "h_T_turn_med": med(AT.h_T_turn) if "h_T_turn" in AT else None,
           "off_24h_share": share(AT.off_24h) if "off_24h" in AT else None, "never_left_share": share(A.never_left) if "never_left" in A else None}
    return out


def alarm_rows(D, B, eps, side):
    """The no-hindsight alarm: everything from the alarm bar T on, at fixed horizons (no E, no S)."""
    tms, c, eq, pos = D["tms"], D["c"], B["eq"], B["pos"]
    adv, rows = -side, []
    for e in eps:
        T = e["T"]
        if tms[-1] - tms[T] < 7 * DAY:
            continue
        r = {"market": D["m"], "t_T": int(tms[T]), "x": e["x"], "pos_T": int(pos[T]), "adv_T": bool(pos[T] == adv)}
        for k, d in (("1d", 1), ("7d", 7)):
            j = at_or_before(tms, tms[T] + d * DAY)
            r["chg_" + k], r["low_" + k], r["mkt_" + k] = (eq[j] / eq[T] - 1) * 100, min(0.0, (eq[T:j + 1].min() / eq[T] - 1) * 100), (c[j] / c[T] - 1) * 100
        rows.append(r)
    return rows


def any_time(D, B, side):
    """Yardstick added beside the alarm: the book's next 7 days from EVERY close at which it held the hurt side."""
    tms, eq, pos = D["tms"], B["eq"], B["pos"]
    k = np.flatnonzero((pos == -side) & (np.arange(len(pos)) >= max(D["first"], B["lo"])) & (tms + 7 * DAY <= tms[-1]))
    j = np.searchsorted(tms, tms[k] + 7 * DAY, side="right") - 1
    return (eq[j] / eq[k] - 1) * 100


def usual(D, B, eps, side):
    """Yardstick added after the first read: what the same book did over spans of the SAME lengths as these episodes,
    started at any close (one in 96) at which it held the hurt side. -> (changes %, gave-back shares where in profit)."""
    tms, eq, pos = D["tms"], B["eq"], B["pos"]
    k = np.flatnonzero(pos == -side)
    k = k[k >= max(D["first"], B["lo"])][::96]
    prof = np.array([back_change(D, B, i, 30)[1] for i in k])
    chg, gb = [], []
    for e in eps:
        if pos[e["S"]] != -side:
            continue
        d = tms[e["E"]] - tms[e["S"]]
        for i, u in zip(k, prof):
            if tms[i] + d > tms[-1]:
                continue
            j = at_or_before(tms, tms[i] + d)
            chg.append((eq[j] / eq[i] - 1) * 100)
            if u == u and u > 0:
                gb.append((eq[i] - eq[i:j + 1].min()) / u)
    return chg, gb


# ------------------------------------------------------------------ the group
def on_grid(grid, D, arr, before):
    i = np.searchsorted(D["tms"], grid, side="right") - 1
    out = np.where(i >= 0, arr[np.maximum(i, 0)], before)
    return np.where(np.isfinite(out), out, before)


def worst_windows(grid, idx, days, k=10):
    w = days * 96
    ch = idx[w:] / idx[:-w] - 1.0
    free, out = np.ones(len(ch), bool), []
    while len(out) < k and free.any():
        j = int(np.argmin(np.where(free, ch, np.inf)))
        if not free[j] or ch[j] >= 0:
            break
        out.append((j, j + w, float(ch[j] * 100)))
        free[max(0, j - w + 1):j + w] = False                     # no overlap with a window already taken
    return out, ch


def jd(x):
    return pd.Timestamp(int(x), unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")


def analyse(work, since=None):
    """Every registered number from the books in `work`. since: (extra look) only episodes with E at or after this time."""
    Ds = dict((m, load_market(m, work)) for m in MARKETS)
    res = {"sizes": {}, "window": {}}
    eps = {}
    for m, D in Ds.items():
        tms, c, f = D["tms"], D["c"], D["first"]
        res["window"][m] = [jd(tms[f]), jd(tms[-1])]
        for sp, q in SPEEDS.items():
            for side, sn in ((1, "rally"), (-1, "fall")):
                mv = plain_move(tms, c, q["win"] * DAY, side)
                X = float(np.percentile(mv[f:], q["pct"]))
                res["sizes"].setdefault(sp, {}).setdefault(sn, {})[m] = round(X * 100, 3)
                eps[(m, sp, sn)] = episodes(tms, c, f, q["win"] * DAY, q["cap"] * DAY, mv, X, side)
                if sp != "milder":
                    P = prior_pct(mv, tms, q["pct"], MIN_PRIOR)
                    eps[(m, sp + "_alarm", sn)] = episodes(tms, c, f, q["win"] * DAY, q["cap"] * DAY, mv, P, side)
                    res["sizes"].setdefault(sp + "_alarm_last", {}).setdefault(sn, {})[m] = round(float(P[-1]) * 100, 3)
    res["counts"] = dict(("%s %s %s" % k, len(v)) for k, v in eps.items())
    with open(os.path.join(work, "sizes_before_books.json"), "w") as fh:       # written before any book is read
        json.dump(dict(res, written_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), fh, indent=1)
    say("sizes and episodes written before any book was read")
    if since is not None:
        t0 = pd.Timestamp(since, tz="UTC").value // 10 ** 6
        for k in list(eps):
            eps[k] = [e for e in eps[k] if Ds[k[0]]["tms"][e["E"]] >= t0]
    Bs = dict(((m, k), load_book(Ds[m], k)) for m in MARKETS for k in KINDS)
    mids = dict((m, (D["tms"][D["first"]] + D["tms"][-1]) // 2) for m, D in Ds.items())
    if since is not None:                                         # the extra look: its few episodes one by one, no tables
        few = [dict(measure(Ds[m], Bs[(m, kind)], e, side, mids[m]), kind=kind, speed=sp, what=sn) for kind in KINDS
               for sp in SPEEDS for side, sn in ((1, "rally"), (-1, "fall")) for m in MARKETS for e in eps[(m, sp, sn)]]
        return res, pd.DataFrame(few), (Ds, Bs, eps)
    res["cells"], res["alarm"], rows = {}, {}, []
    for kind in KINDS:
        for sp in SPEEDS:
            for side, sn in ((1, "rally"), (-1, "fall")):
                R = pd.DataFrame([measure(Ds[m], Bs[(m, kind)], e, side, mids[m]) for m in MARKETS for e in eps[(m, sp, sn)]])
                R.insert(0, "kind", kind), R.insert(1, "speed", sp), R.insert(2, "what", sn)
                rows.append(R)
                cell = {"all": summary(R), "h1": summary(R[R.half == 1]), "h2": summary(R[R.half == 2]), "after_move": summary(R[R.after_move]),
                        "after_move_in_profit": summary(R[R.after_move & (R.prof30_pct > 0)]),
                        "markets": dict((m, summary(R[R.market == m])) for m in MARKETS)}
                us = [usual(Ds[m], Bs[(m, kind)], eps[(m, sp, sn)], side) for m in MARKETS]
                uc, ug = np.concatenate([u[0] for u in us]), np.concatenate([u[1] for u in us])
                cell["usual"] = {"chg_med": med(uc), "lost_share": share(uc < 0), "gave_half_share": share(ug >= 0.5), "gave_all_share": share(ug >= 1.0)}
                res["cells"]["%s %s %s" % (kind, sp, sn)] = cell
                if sp == "milder":
                    continue
                al = pd.DataFrame([r for m in MARKETS for r in alarm_rows(Ds[m], Bs[(m, kind)], eps[(m, sp + "_alarm", sn)], side)])
                if not len(al):
                    continue
                ref = np.concatenate([any_time(Ds[m], Bs[(m, kind)], side) for m in MARKETS])
                h = al[al.adv_T]
                res["alarm"]["%s %s %s" % (kind, sp, sn)] = {
                    "n": int(len(al)), "adv_T": int(len(h)), "chg_1d_med": med(h.chg_1d), "chg_7d_med": med(h.chg_7d),
                    "chg_7d_mean": round(float(h.chg_7d.mean()), 2) if len(h) else None, "low_7d_med": med(h.low_7d),
                    "chg_7d_worst": round(float(h.chg_7d.min()), 2) if len(h) else None, "chg_7d_lost_share": share(h.chg_7d < 0),
                    "mkt_7d_med": med(al.mkt_7d), "mkt_7d_on_share": share(al.mkt_7d * side > 0),
                    "any_time_7d_med": med(ref), "any_time_7d_mean": round(float(np.mean(ref)), 2), "any_time_lost_share": share(ref < 0)}
    E = pd.concat(rows, ignore_index=True)
    # ---- joint
    t0, t1 = min(D["tms"][D["first"]] for D in Ds.values()), max(D["tms"][-1] for D in Ds.values())
    grid = np.arange(t0, t1 + 1, BAR, dtype=np.int64)
    res["joint"], spans = {"grid": [jd(t0), jd(t1)]}, {}
    for sp in SPEEDS:
        for sn in ("rally", "fall"):
            s = [(m, int(Ds[m]["tms"][e["S"]]), int(Ds[m]["tms"][e["E"]])) for m in MARKETS for e in eps[(m, sp, sn)]]
            spans[(sp, sn)] = s
            inside = np.zeros((len(MARKETS), len(grid)), bool)
            for m, a, b in s:
                inside[MARKETS.index(m), np.searchsorted(grid, a):np.searchsorted(grid, b, side="right")] = True
            nin = inside.sum(axis=0)
            br = [len({m2 for m2, a2, b2 in s if a2 <= b and b2 >= a}) for m, a, b in s]
            mx = int(nin.max())
            at = np.flatnonzero(nin == mx)
            res["joint"]["%s %s" % (sp, sn)] = {
                "episodes": len(s), "breadth_counts": dict((str(k), int(v)) for k, v in sorted(pd.Series(br).value_counts().items())),
                "time_share": dict((k, round(float(x.mean()) * 100, 2)) for k, x in (("0", nin == 0), ("1", nin == 1), ("2", nin == 2), ("3+", nin >= 3))),
                "most_at_once": mx, "when": sorted({jd(grid[i])[:10] for i in at})[:12],
                "who": [m for i, m in enumerate(MARKETS) if inside[i, at[0]]] if mx else []}
    for kind in KINDS:
        eg = np.stack([on_grid(grid, Ds[m], Bs[(m, kind)]["eq"], 10000.0) for m in MARKETS])
        pg = np.stack([on_grid(grid, Ds[m], Bs[(m, kind)]["pos"].astype(float), 0.0) for m in MARKETS])
        cg = np.stack([on_grid(grid, Ds[m], Ds[m]["c"], np.nan) for m in MARKETS])
        out = {}
        for (sp, sn), s in spans.items():
            rr = []
            for m, a, b in s:
                i, j = np.searchsorted(grid, a), np.searchsorted(grid, b)
                tot = (eg[:, i:j + 1] / eg[:, i:i + 1] * 10000.0).sum(axis=0)
                each = (eg[:, j] / eg[:, i] - 1) * 100
                rr.append({"market": m, "a": a, "b": b, "each": each, "from": jd(a), "to": jd(b), "breadth": len({m2 for m2, a2, b2 in s if a2 <= b and b2 >= a}),
                           "chg": (tot[-1] / tot[0] - 1) * 100, "low": min(0.0, (tot.min() / tot[0] - 1) * 100), "shorts": int((pg[:, i] < 0).sum())})
            r = pd.DataFrame(rr)
            if not len(r):
                continue
            bands = {"all": r, "1": r[r.breadth == 1], "2": r[r.breadth == 2], "3+": r[r.breadth >= 3]}
            j3, n3, end = bands["3+"].sort_values("a"), 0, -1
            for q in j3.itertuples():                             # overlapping episodes are one stretch of time, not several facts
                n3, end = (n3 + 1 if q.a > end else n3), max(end, q.b)
            r = r.drop(columns=["a", "b", "each"])
            out["%s %s" % (sp, sn)] = {
                "stretches_3plus": n3,
                "each_book_3plus_mean": dict((m, round(float(np.mean([x[i] for x in j3.each])), 2)) for i, m in enumerate(MARKETS)) if len(j3) else {},
                "by_breadth": dict((k, {"n": int(len(x)), "chg_med": med(x.chg), "chg_mean": round(float(x.chg.mean()), 2) if len(x) else None, "low_med": med(x.low),
                                        "chg_worst": round(float(x.chg.min()), 2) if len(x) else None, "low_worst": round(float(x.low.min()), 2) if len(x) else None,
                                        "lost_share": share(x.chg < 0)}) for k, x in bands.items()),
                "worst5": [dict(q, chg=round(q["chg"], 2), low=round(q["low"], 2)) for q in r.sort_values("chg").head(5).to_dict("records")]}
        step = np.zeros((len(MARKETS), len(grid)))
        step[:, 1:] = eg[:, 1:] / eg[:, :-1] - 1.0
        idx = np.cumprod(1.0 + step.mean(axis=0))
        dd = idx / np.maximum.accumulate(idx) - 1
        lowi = int(np.argmin(dd))
        pk = int(np.argmax(idx[:lowi + 1]))
        gi = {"change_pct": round((idx[-1] - 1) * 100, 2), "worst_fall_pct": round(float(dd[lowi]) * 100, 2), "worst_fall": [jd(grid[pk]), jd(grid[lowi])]}

        def inside_n(a, b, sn):
            return sorted({m for m, x, y in spans[("swing", sn)] if x <= b and y >= a}, key=MARKETS.index)
        for days in (7, 30):
            ws, ch = worst_windows(grid, idx, days)
            L = []
            for i, j, pct in ws:
                a, b = int(grid[i]), int(grid[j])
                L.append({"from": jd(a), "to": jd(b), "chg": round(pct, 2), "rally": inside_n(a, b, "rally"), "fall": inside_n(a, b, "fall"),
                          "short_at_start": [m for q, m in enumerate(MARKETS) if pg[q, i] < 0], "long_at_start": [m for q, m in enumerate(MARKETS) if pg[q, i] > 0],
                          "markets": dict((m, round((cg[q, j] / cg[q, i] - 1) * 100, 1) if np.isfinite(cg[q, i]) else None) for q, m in enumerate(MARKETS)),
                          "books": dict((m, round((eg[q, j] / eg[q, i] - 1) * 100, 1)) for q, m in enumerate(MARKETS))})
            every = np.arange(0, len(ch), 96)                       # yardstick added: the same count for a window starting on any day
            nr = np.array([len(inside_n(int(grid[i]), int(grid[i + days * 96]), "rally")) for i in every])
            nf = np.array([len(inside_n(int(grid[i]), int(grid[i + days * 96]), "fall")) for i in every])
            gi["worst_%dd" % days] = L
            gi["any_%dd" % days] = {"windows": int(len(every)), "rally_3plus_share": share(nr >= 3), "fall_3plus_share": share(nf >= 3),
                                    "chg_med_rally_3plus": med(ch[every][nr >= 3] * 100), "chg_med_else": med(ch[every][nr < 3] * 100),
                                    "chg_med_fall_3plus": med(ch[every][nf >= 3] * 100), "chg_med_rally_0": med(ch[every][nr == 0] * 100)}
        out["index"] = gi
        res["joint"][kind] = out
    # ---- the reading lines (swing speed)
    res["lines"] = {}
    for kind in KINDS:
        def lines(sel):
            R = E[(E.kind == kind) & (E.speed == sel[0])]
            R = R if sel[1] is None else R[R.market == sel[1]]
            up, dn = R[R.what == "rally"], R[R.what == "fall"]
            g = up[up.adv_S].gave_back.dropna()
            u, d = med(up[up.adv_S].chg), med(dn[dn.adv_S].chg)
            o = {"L2_n": int(up.adv_T.sum()), "L2_share": share(up[up.adv_T].off_24h), "L3_n": int(len(g)), "L3_share": share(g >= 0.5),
                 "L4_rally_n": int(up.adv_S.sum()), "L4_rally_med": u, "L4_fall_n": int(dn.adv_S.sum()), "L4_fall_med": d}
            a = o["L2_share"]
            o["L2"] = None if a is None else "it usually steps aside within a day" if a >= 50 else "it usually stays short" if a < 25 else "sometimes"
            a = o["L3_share"]
            o["L3"] = None if a is None else ("a big rally has usually taken back at least half of the month's profit" if a >= 50
                                              else "it usually has not" if a < 25 else "about as often as not")
            o["L4"] = None if u is None or d is None else "about the same" if abs(u - d) < 0.5 else "rallies met short are the worse side" if u < d else "falls met long are the worse side"
            return o
        n3 = sum(len(w["rally"]) >= 3 for w in res["joint"][kind]["index"]["worst_30d"])
        L = lines(("swing", None))
        L["L1_count"], L["L1_of"] = n3, len(res["joint"][kind]["index"]["worst_30d"])
        L["L1"] = ("the group's worst months came with joint rallies" if n3 >= 5 else
                   "they did not: the worst months were not joint rallies" if n3 <= 2 else "mixed")
        res["lines"][kind] = {"pooled": L, "sudden": lines(("sudden", None)), "milder": lines(("milder", None)),
                              "markets": dict((m, lines(("swing", m))) for m in MARKETS)}
    return res, E, (Ds, Bs, eps)


# ------------------------------------------------------------------ the commands
def check_reference(work):
    mk = json.load(open(os.path.join(work, "meta_fx.json"), encoding="utf-8"))["markets"]["USDJPY"]["books"]
    out = {}
    for kind, name in (("b_trail", "b_trail"), ("setups", "b_targets")):
        g, n = REF[name]
        out[name] = {"h169": [g, n], "here": [mk[kind]["gain_pct"], mk[kind]["trades"]],
                     "same": bool(mk[kind]["gain_pct"] == g and mk[kind]["trades"] == n)}
    return out


def hashes(folder):
    fs = [p for p in glob.glob(os.path.join(folder, "*.csv")) + glob.glob(os.path.join(folder, "sources", "*")) if os.path.isfile(p)]
    return dict((os.path.relpath(p, folder).replace("\\", "/"), sha(p)) for p in sorted(fs))


def meta_of(work):
    return dict((g, json.load(open(os.path.join(work, "meta_%s.json" % g), encoding="utf-8"))) for g in GROUPS)


def cmd_read():
    os.makedirs(OUT, exist_ok=True)
    res, E, _ = analyse(WORK)
    out = {"registered": "H171, research/HYPOTHESES.md", "version": CFG["version"],
           "read_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "check_usdjpy": check_reference(WORK),
           "groups": meta_of(WORK)}
    main, used = hashes(SRC), hashes(DATA)
    out["sha256_main_checkout"] = dict((k, v) for k, v in main.items() if k in used)
    out["copy_equals_main"] = [k for k, v in used.items() if main.get(k) != v] or "every file the replay could read is the main checkout's, byte for byte"
    out.update(res)
    old = os.path.join(OUT, "results.json")
    if os.path.exists(old):
        prev = json.load(open(old, encoding="utf-8"))
        if "extra_not_registered" in prev:
            out["extra_not_registered"] = prev["extra_not_registered"]
    with open(old, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, default=str)
    cols = [c for c in E.columns if c not in ("S", "T", "E")]
    E = E[cols].copy()
    for k in ("t_S", "t_T", "t_E"):
        E[k] = [jd(x) for x in E[k]]
    E.round(3).to_csv(os.path.join(WORK, "episodes_all.csv"), index=False)
    E[E.speed == "swing"].round(2).to_csv(os.path.join(OUT, "episodes_swing.csv"), index=False)
    write_report(out)


def cmd_extra():
    """NOT registered. WORK = books replayed on the 12 Dec server bars; only 10 Nov to 12 Dec 2026 is read."""
    t0 = pd.Timestamp("2026-11-10", tz="UTC").value // 10 ** 6
    res, E, (Ds, Bs, eps) = analyse(WORK, since="2026-11-10")
    x = {"note": "NOT registered: the 12 Dec 2026 server backup's bars, full replay from 2020, read from 10 Nov 2026 on only",
         "sizes": res["sizes"], "markets": {}, "group": {}, "episodes": []}
    t1 = max(D["tms"][-1] for D in Ds.values())
    grid = np.arange(t0, t1 + 1, BAR, dtype=np.int64)
    for m, D in Ds.items():
        i = at_or_before(D["tms"], t0)
        c = D["c"][i:]
        lowp = int(np.argmin(c))
        r = {"to": jd(D["tms"][-1]), "price_chg": round((c[-1] / c[0] - 1) * 100, 1), "price_low_at": jd(D["tms"][i + lowp]),
             "price_from_low": round((c[-1] / c[lowp] - 1) * 100, 1), "books": {}}
        for kind in KINDS:
            B = Bs[(m, kind)]
            e = B["eq"][i:]
            tr = B["tr"][B["tr"].i_in > i]
            at = at_or_before(D["tms"], pd.Timestamp("2026-12-05", tz="UTC").value // 10 ** 6)
            r["books"][kind] = {"chg": round((e[-1] / e[0] - 1) * 100, 2), "worst_fall": round(float((e / np.maximum.accumulate(e) - 1).min()) * 100, 2),
                                "chg_to_5dec": round((B["eq"][at] / e[0] - 1) * 100, 2), "chg_from_5dec": round((e[-1] / B["eq"][at] - 1) * 100, 2),
                                "short_pnl_pct": round(float(tr[tr.side < 0].pnl_usd.sum() / e[0] * 100), 2), "short_n": int((tr.side < 0).sum()),
                                "long_pnl_pct": round(float(tr[tr.side > 0].pnl_usd.sum() / e[0] * 100), 2), "long_n": int((tr.side > 0).sum()),
                                "pos_now": int(B["pos"][-1])}
        lf = os.path.join(os.environ.get("H171_LIVE_TRADES", ""), "shadow_trades_b_trail_%s.csv" % m)
        if os.path.exists(lf):                                    # the LIVE book's own closed trades (the backup's file)
            d = pd.read_csv(lf)
            d5 = d[d.t_out_ms >= pd.Timestamp("2026-12-05", tz="UTC").value // 10 ** 6]
            r["live_b_trail"] = {"n": int(len(d)), "pnl_usd": round(float(d.pnl_usd.sum())), "short_n": int((d.side < 0).sum()),
                                 "short_usd": round(float(d[d.side < 0].pnl_usd.sum())), "since_5dec_n": int(len(d5)), "since_5dec_usd": round(float(d5.pnl_usd.sum()))}
        x["markets"][m] = r
    for kind in KINDS:
        eg = np.stack([on_grid(grid, Ds[m], Bs[(m, kind)]["eq"], 10000.0) for m in MARKETS])
        v = (eg / eg[:, :1]).mean(axis=0)
        dd = v / np.maximum.accumulate(v) - 1
        j = int(np.argmin(dd))
        x["group"][kind] = {"chg": round((v[-1] - 1) * 100, 2), "worst_fall": round(float(dd[j]) * 100, 2), "worst_fall_from": jd(grid[int(np.argmax(v[:j + 1]))]), "worst_fall_to": jd(grid[j])}
    S = E[(E.speed != "milder")]
    for r in S.to_dict("records"):
        x["episodes"].append(dict((k, (jd(r[k]) if k in ("t_S", "t_T", "t_E") else round(r[k], 2) if isinstance(r[k], float) else r[k]))
                                  for k in ("kind", "speed", "what", "market", "t_S", "t_T", "t_E", "ended", "move_SE", "pos_S", "pos_T", "chg", "low", "chg_T", "prof30_pct", "gave_back", "new_adv")))
    p = os.path.join(OUT, "results.json")
    out = json.load(open(p, encoding="utf-8"))
    out["extra_not_registered"] = x
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, default=str)
    write_report(out)


def f2(x, sign=True):
    return "-" if x is None or x != x else ("%+.2f" if sign else "%.2f") % x


def pc(x):
    return "-" if x is None or x != x else "%.0f%%" % x


# Written by hand after the first read (12 Dec 2026), from results.json; the tables below it are printed by the code.
WORDS = """
## In plain words

1. **A sudden rise met short costs a book about 6% in about a day, and most of it is gone before anyone can call it a rally.**
   At the 24-hour speed the Setups books were short at the start of 228 of 405 rallies: they lost in 86%, median -5.75%
   (BTC -10.3%, ETH -12.1%, the other six -2.3% to -7.1%; worst -37.5%). `b_trail`: 235, 88%, -6.57%. On an ordinary day
   while short, the same length of time costs a median -0.1%. Nearly all of it falls between the low S and the trigger T
   (median -5.75%); from T to the top the median is only -0.46%. By T more than a third of those books are no longer short.
2. **All eight together lose less than one book does, and the group's worst months were mostly not joint rallies.**
   With three or more markets in a sudden rally at once (115 episodes, but only 25 separate stretches of time) the eight
   Setups books together lost in 68%, median -2.5% (about $2,000 of $80,000), worst -8.8%. Of the ten worst 30-day falls
   3 had a joint rally (any 30 days: 16%). In all ten the shorts AND the longs lost: most were months of small moves back
   and forth, not one big move. The exception is the case that looks most like today: 18 March 2020, just after a crash,
   six of the six running books short, then six markets rose together: -12.4% in 7 days, -14.7% in 30.
3. **It takes back recent profit, but a short gives back a lot in any case.** Short with a 30-day profit at the low of a
   7-day rally: half or more given back in 81% (Setups) and 84% (`b_trail`). Started on any day, over the same lengths
   of time, the same books gave back half or more in 57%. S is the low by definition, so the short is at its best mark
   there: part of the 81% is hindsight, not danger.
4. **The books step out of the short within a day about half the time, and turn long late.** From the trigger the median
   is 1 to 2 days to leave the short and 6 to 9 days to the first long. In 70% to 84% of the 7-day rallies, and 40% to
   47% of the sudden ones, the book opened a NEW short inside the rally.
5. **The no-hindsight alarm is weak.** Short when the 24-hour alarm rang (140 Setups alarms): next 7 days median -2.3%,
   mean -2.3%, against -0.7% and -0.5% at any time short. At the 7-day speed there are 22 to 25 cases and `b_trail` even
   made money on average. Nothing here was tested for significance.

**Read with care.** S, E and the size of a "big rally" use hindsight. The books themselves lose over this history (seven
of the eight Setups books and all eight `b_trail` books end below $10,000), today's engine is replayed on the years its
own choices were made on, and falls are measured at 15-minute closes, so the worst moments inside a bar are missed. Two
thirds of the 7-day rallies are in the first half of the window (2020 to 2023): the BTC bar (29.5% in 7 days) is so high
that the +23% rise of 5 to 9 December 2026 does not count as a 7-day rally, only as a sudden one. Overlapping markets
and the two book kinds share entries, so the counts are far fewer independent facts than they look.

**Yardsticks added after the first read** (not registered, they change no line): "the same lengths on any day", "any time
short" beside the alarm, the share of all windows beside L1, the split of the loss at T, each book's mean in joint rallies.
"""


def write_report(o):
    names = {"setups": "the Setups books (trail on BTC and ETH, targets on the other six)", "b_trail": "`b_trail` on all eight"}
    L = ["# H171: rally fire drill (history; descriptive, no pass and no fail)", ""]
    chk = o["check_usdjpy"]
    bad = [k for k, v in chk.items() if not v["same"]]
    L += ["**Check (written into the run):** USDJPY here against H169: " + "; ".join(
        "%s %+.2f%% / %d trades (H169 %+.2f%% / %d)" % (k, v["here"][0], v["here"][1], v["h169"][0], v["h169"][1]) for k, v in chk.items())
        + (". **The same.**" if not bad else ". **DIFFERENT on %s: read everything below with that in mind.**" % ", ".join(bad)), ""]
    L += [WORDS.strip(), ""]
    L += ["## The reading lines (registered; swing speed, all eight markets pooled)", "", "| Line | Setups books | `b_trail` |", "|---|---|---|"]
    a, b = o["lines"]["setups"]["pooled"], o["lines"]["b_trail"]["pooled"]
    L += ["| L1, worst ten 30-day falls with 3+ markets in a rally | %d of %d: %s | %d of %d: %s |" % (a["L1_count"], a["L1_of"], a["L1"], b["L1_count"], b["L1_of"], b["L1"]),
          "| L2, short at the trigger, not short within 24 h | %s of %d: %s | %s of %d: %s |" % (pc(a["L2_share"]), a["L2_n"], a["L2"], pc(b["L2_share"]), b["L2_n"], b["L2"]),
          "| L3, short at the start with a 30-day profit, half or more given back | %s of %d: %s | %s of %d: %s |" % (pc(a["L3_share"]), a["L3_n"], a["L3"], pc(b["L3_share"]), b["L3_n"], b["L3"]),
          "| L4, median change: rally met short / fall met long | %s%% (%d) / %s%% (%d): %s | %s%% (%d) / %s%% (%d): %s |" % (
              f2(a["L4_rally_med"]), a["L4_rally_n"], f2(a["L4_fall_med"]), a["L4_fall_n"], a["L4"], f2(b["L4_rally_med"]), b["L4_rally_n"], f2(b["L4_fall_med"]), b["L4_fall_n"], b["L4"]), ""]
    for kind in KINDS:
        L += ["Per market, %s:" % names[kind], "", "| Market | L2 off within 24 h | L3 half given back | L4 rally met short | L4 fall met long | L4 |", "|---|---|---|---|---|---|"]
        for m in MARKETS:
            r = o["lines"][kind]["markets"][m]
            L.append("| %s | %s of %d | %s of %d | %s%% (%d) | %s%% (%d) | %s |" % (m, pc(r["L2_share"]), r["L2_n"], pc(r["L3_share"]), r["L3_n"], f2(r["L4_rally_med"]), r["L4_rally_n"], f2(r["L4_fall_med"]), r["L4_fall_n"], r["L4"] or "-"))
        for sp in ("sudden", "milder"):
            r = o["lines"][kind][sp]
            L.append("| all, %s | %s of %d | %s of %d | %s%% (%d) | %s%% (%d) | %s |" % (sp, pc(r["L2_share"]), r["L2_n"], pc(r["L3_share"]), r["L3_n"], f2(r["L4_rally_med"]), r["L4_rally_n"], f2(r["L4_fall_med"]), r["L4_fall_n"], r["L4"] or "-"))
        L.append("")
    L += ["## The books replayed, and the size of a big rally", "",
          "| Market | From | To | Big rally, 7 days | Big rally, 24 h | Big fall, 7 days | Rallies (swing / sudden) | Setups book: gain, worst fall, trades | `b_trail`: gain, worst fall, trades |", "|---|---|---|---|---|---|---|---|---|"]
    mk = dict((m, g["markets"][m]) for g in o["groups"].values() for m in g["markets"])
    for m in MARKETS:
        z = o["sizes"]
        bk = [mk[m]["books"][k] for k in KINDS]
        L.append("| %s | %s | %s | %.2f%% | %.2f%% | %.2f%% | %d / %d | %s | %s |" % (
            m, o["window"][m][0][:10], o["window"][m][1][:10], z["swing"]["rally"][m], z["sudden"]["rally"][m], z["swing"]["fall"][m],
            o["counts"]["%s swing rally" % m], o["counts"]["%s sudden rally" % m],
            *["%+.1f%%, %.1f%%, %d" % (q["gain_pct"], q["worst_fall_pct"], q["trades"]) for q in bk]))
    L += ["", "The size is the 99th percentile over the whole window: hindsight in its level. Starts and ends (S, E) are hindsight too.", "",
          "## One market at a time: what a rally did to the book", "", "Percent of the book's own marked equity at S, medians unless said. \"Short\" = the book was short at S.", ""]

    def block(key, adv):
        c = o["cells"][key]
        T = ["| Set | Episodes | %s at S / at T | Market move | Change S to E, all | Change, %s at S: median / mean / worst | Lowest point: median / worst | Lost | 30-day profit before | Open profit at S (R) | New %ss opened inside |" % (adv, adv.lower(), adv.lower()),
             "|---|---|---|---|---|---|---|---|---|---|---|"]
        sets = [("all", c["all"]), ("first half", c["h1"]), ("second half", c["h2"]), ("%s, %s at S" % ("after a 30-day fall" if adv == "Short" else "after a 30-day rise", adv.lower()), c["after_move"]), ("the same, book in 30-day profit", c["after_move_in_profit"])] + list(c["markets"].items())
        for n, s in sets:
            if not s["n"]:
                T.append("| %s | 0 | | | | | | | | | |" % n)
                continue
            T.append("| %s | %d | %d / %d | %s%% | %s | %s / %s / %s | %s / %s | %s | %s | %s | %s a piece, in %s |" % (
                n, s["n"], s["adv_S"], s["adv_T"], f2(s["move_med"]), f2(s["all_chg_med"]), f2(s["adv_chg_med"]), f2(s["adv_chg_mean"]), f2(s["adv_chg_worst"]),
                f2(s["adv_low_med"]), f2(s["adv_low_worst"]), pc(s["adv_lost_share"]), f2(s["prof30_med"]), f2(s["open_r_med"]), f2(s["new_adv_mean"], False), pc(s["new_adv_share"])))
        s = c["all"]
        T += ["", "Given back (the lowest point as a share of the last 30 days' profit; %d episodes that had one): median %s, half or more %s, all or more %s. Hours from S to the first close not %s: %s, to the first close on the right side: %s. From T: %s and %s. Never left the wrong side inside the episode: %s. Trades closed inside: %s, their sum %s R, full stop-outs %s, trail exits %s a piece." % (
            s["gave_n"], "-" if s["gave_med"] is None else "%.2f times" % s["gave_med"], pc(s["gave_half_share"]), pc(s["gave_all_share"]), adv.lower(), f2(s["h_S_off_med"], False), f2(s["h_S_turn_med"], False),
            f2(s["h_T_off_med"], False), f2(s["h_T_turn_med"], False), pc(s["never_left_share"]), f2(s["closed_mean"], False), f2(s["sum_r_mean"]), f2(s["full_stops_mean"], False), f2(s["trail_outs_mean"], False)), ""]
        T += ["Where the loss falls (met %s at S): from S to the trigger T %s%%, from T to E %s%% (medians)." % (adv.lower(), f2(s["adv_S_to_T_med"]), f2(s["adv_T_to_E_med"])), ""]
        u = c["usual"]
        T += ["Yardstick (added after the first read): the same books over spans of the same lengths, started on ANY day they were %s: median %s%%, lost %s; in 30-day profit at the start, half or more given back %s, all %s." % (
            adv.lower(), f2(u["chg_med"]), pc(u["lost_share"]), pc(u["gave_half_share"]), pc(u["gave_all_share"])), ""]
        return T
    for kind in KINDS:
        L += ["### Rallies, 7-day speed, %s" % names[kind], ""] + block("%s swing rally" % kind, "Short")
        L += ["### Sudden rallies, 24-hour speed, %s" % names[kind], ""] + block("%s sudden rally" % kind, "Short")
        L += ["### The mirror: big falls, 7-day speed, %s" % names[kind], ""] + block("%s swing fall" % kind, "Long")
    L += ["The milder cut (97.5th percentile) and the sudden falls are in results.json (`cells`).", "",
          "## The no-hindsight alarm (from the alarm bar on only)", "",
          "The yardstick column is added here: the book's next 7 days from every close at which it held that side, alarm or not.", "",
          "| Book kind, speed, side | Alarms (7 days of bars after) | Held the hurt side | Next day, median | Next 7 days: median / mean / worst | Lost | Any time: median / mean / lost | Market's next 7 days, median / went on |", "|---|---|---|---|---|---|---|---|"]
    for k, r in o["alarm"].items():
        L.append("| %s | %d | %d | %s | %s / %s / %s | %s | %s / %s / %s | %s / %s |" % (k, r["n"], r["adv_T"], f2(r["chg_1d_med"]), f2(r["chg_7d_med"]), f2(r["chg_7d_mean"]), f2(r["chg_7d_worst"]),
                 pc(r["chg_7d_lost_share"]), f2(r["any_time_7d_med"]), f2(r["any_time_7d_mean"]), pc(r["any_time_lost_share"]), f2(r["mkt_7d_med"]), pc(r["mkt_7d_on_share"])))
    L += ["", "## All eight together", "", "### How often rallies come together", "", "| Speed, side | Episodes | Share of time with 0 / 1 / 2 / 3+ markets inside one | Markets overlapping, count of episodes | Most at once |", "|---|---|---|---|---|"]
    for sp in SPEEDS:
        for sn in ("rally", "fall"):
            j = o["joint"]["%s %s" % (sp, sn)]
            ts = j["time_share"]
            L.append("| %s %s | %d | %.1f / %.1f / %.1f / %.1f%% | %s | %d (%s; first: %s) |" % (sp, sn, j["episodes"], ts["0"], ts["1"], ts["2"], ts["3+"],
                     ", ".join("%s: %s" % kv for kv in j["breadth_counts"].items()), j["most_at_once"], ", ".join(j["who"]), ", ".join(j["when"][:3])))
    L += ["", "### The eight books together inside a rally (each reset to $10,000 at S)", "",
          "| Book kind, speed, side | Markets overlapping | Episodes | Group change: median / mean / worst | Lowest point: median / worst | Lost |", "|---|---|---|---|---|---|"]
    for kind in KINDS:
        for key in ("swing rally", "sudden rally", "swing fall", "sudden fall"):
            for k, r in o["joint"][kind][key]["by_breadth"].items():
                L.append("| %s %s | %s | %d | %s / %s / %s%% | %s / %s%% | %s |" % (kind, key, k, r["n"], f2(r["chg_med"]), f2(r["chg_mean"]), f2(r["chg_worst"]), f2(r["low_med"]), f2(r["low_worst"]), pc(r["lost_share"])))
    L += ["", "The 3+ rows are few separate facts: overlapping episodes are one stretch of time. " + "; ".join(
        "%s %s: %d stretches, each book's mean change %s" % (kind, key, o["joint"][kind][key]["stretches_3plus"], ", ".join(
            "%s %+.1f" % (SHORT[m], v) for m, v in o["joint"][kind][key]["each_book_3plus_mean"].items())) for kind in KINDS for key in ("swing rally", "sudden rally")) + "."]
    L += ["", "The five worst joint rally episodes (7-day speed):", "", "| Book kind | Market | From | To | Overlapping | Books short at S | Group change | Lowest |", "|---|---|---|---|---|---|---|---|"]
    for kind in KINDS:
        for r in o["joint"][kind]["swing rally"]["worst5"]:
            L.append("| %s | %s | %s | %s | %d | %d | %+.2f%% | %+.2f%% |" % (kind, r["market"], r["from"], r["to"], r["breadth"], r["shorts"], r["chg"], r["low"]))
    L += ["", "### The group's worst falls, whatever caused them", ""]
    for kind in KINDS:
        g = o["joint"][kind]["index"]
        L += ["**%s.** Group index over the window %+.1f%%, largest fall %.1f%% (%s to %s)." % (names[kind][0].upper() + names[kind][1:], g["change_pct"], g["worst_fall_pct"], g["worst_fall"][0][:10], g["worst_fall"][1][:10]), ""]
        for days in (30, 7):
            q = g["any_%dd" % days]
            L += ["Ten worst %d-day falls. Yardstick added: of ALL %d-day windows, %s had 3+ markets in a rally and %s had 3+ in a big fall; the group's median %d-day change was %s%% with 3+ in a rally and %s%% otherwise." % (
                days, days, pc(q["rally_3plus_share"]), pc(q["fall_3plus_share"]), days, f2(q["chg_med_rally_3plus"]), f2(q["chg_med_else"])), "",
                "| From | To | Group | In a rally | In a big fall | Books short / long at the start | Markets (%) | Books (%) |", "|---|---|---|---|---|---|---|---|"]
            for w in g["worst_%dd" % days]:
                sh = lambda d: ", ".join("%s %s" % (SHORT[m], "-" if d[m] is None else "%+.0f" % d[m]) for m in MARKETS)   # noqa: E731
                L.append("| %s | %s | %.1f%% | %d %s | %d %s | %d / %d | %s | %s |" % (w["from"][:10], w["to"][:10], w["chg"], len(w["rally"]), "(" + ", ".join(SHORT[m] for m in w["rally"]) + ")" if w["rally"] else "",
                         len(w["fall"]), "(" + ", ".join(SHORT[m] for m in w["fall"]) + ")" if w["fall"] else "", len(w["short_at_start"]), len(w["long_at_start"]), sh(w["markets"]), sh(w["books"])))
            L.append("")
    x = o.get("extra_not_registered")
    if x:
        L += ["## Extra look, NOT registered: 10 Nov to 12 Dec 2026 on the server's bars", "",
              "The same replay from 2020 on the bars, sources and live reads in the 12 Dec server backup; only the days from 10 Nov are read. It is a replay, not the live record: the live books started flat on 11 Nov, ran older versions of the engine, and learn over a shorter past. One month, one market mood.", "",
              "| Market | Price, whole span | From its low | Setups: whole / to 5 Dec / since | shorts / longs | `b_trail`: whole / to 5 Dec / since | shorts / longs | LIVE `b_trail`, closed trades: all / since 5 Dec |", "|---|---|---|---|---|---|---|---|"]
        for m, r in x["markets"].items():
            c = []
            for k in KINDS:
                q = r["books"][k]
                c += ["%+.1f / %+.1f / %+.1f%%" % (q["chg"], q["chg_to_5dec"], q["chg_from_5dec"]), "%d: %+.1f%% / %d: %+.1f%%" % (q["short_n"], q["short_pnl_pct"], q["long_n"], q["long_pnl_pct"])]
            v = r.get("live_b_trail")
            L.append("| %s | %+.1f%% | %+.1f%% (%s) | %s | %s | %s | %s | %s |" % (m, r["price_chg"], r["price_from_low"], r["price_low_at"][:10], *c,
                     "-" if not v else "%d: %+d$ / %d: %+d$" % (v["n"], v["pnl_usd"], v["since_5dec_n"], v["since_5dec_usd"])))
        L += ["", "A first real drill happened in it: from 5 December BTC rose 23% and ETH 19% off their lows, and both replayed books were short all the way (-19% and -18%). The eight together fell 7.0% in four days, with the month still well up. The live `b_trail` column is dollars on $10,000 a market, closed trades only.", "", "The eight books together: " + "; ".join("%s %+.2f%%, worst fall %.2f%% (%s to %s)" % (k, g["chg"], g["worst_fall"], g["worst_fall_from"][:10], g["worst_fall_to"][:10]) for k, g in x["group"].items()) + ".", "",
              "Rally episodes in it (both speeds):", "", "| Book kind | Speed | Market | S | T | E | Ended by | Move | Held S / T | Book S to E | Lowest | 30-day profit before | Given back |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        side = {-1: "short", 0: "flat", 1: "long"}
        for r in x["episodes"]:
            if r["what"] == "rally":
                L.append("| %s | %s | %s | %s | %s | %s | %s | %+.1f%% | %s / %s | %+.2f%% | %+.2f%% | %s | %s |" % (r["kind"], r["speed"], r["market"], r["t_S"], r["t_T"], r["t_E"], r["ended"], r["move_SE"], side[r["pos_S"]], side[r["pos_T"]], r["chg"], r["low"], f2(r["prof30_pct"]), f2(r["gave_back"], False)))
        L.append("")
    L += ["History can reject, never prove. Nothing here reaches the page, the signals, the vault or any member, and nothing here is a proven edge."]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    say("report written")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "prep":
        for g in sys.argv[2:]:
            cmd_prep(g)
    elif cmd == "read":
        cmd_read()
    elif cmd == "extra":
        cmd_extra()
    elif cmd == "report":
        write_report(json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8")))
    else:
        sys.exit(__doc__)
