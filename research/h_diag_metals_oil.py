# -*- coding: utf-8 -*-
"""h_diag_metals_oil -- descriptive diagnosis (3 Dec 2026): why the Lead on gold/silver almost never reaches 5 and
why the 24h calls on WTI/Brent are a coin flip. Reads only:
  research/out/diag_metals_oil/diag_mo_extract.jsonl.gz   compact rows cut from the live journal on the server
                                                           (asset, time, price, odds, edge, voices, cards)
  research/out/diag_metals_oil/bars/<asset>_15m.csv        the server's stored bars (copied, read only)
  research/out/h130_metals_members/trades_trail_*.csv      H130's joined setups (lead_dir)
Writes research/out/diag_metals_oil/report.txt and summary.json. Changes nothing, gates nothing, proves nothing:
24 live days, one regime, readings looked at after the fact.

    py -3 -X utf8 research/h_diag_metals_oil.py
"""
import gzip
import json
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine15 import data, indicators as ind, labels  # noqa: E402
from engine15.config import CFG  # noqa: E402

OUT = os.path.join(ROOT, "research", "out", "diag_metals_oil")
ASSETS = ("XAUUSD", "XAGUSD", "WTI", "BRENT")
LIVE_FROM = "2026-11-12 00:00"     # the day after each group began voting with its own cards (v5.1, 11 Nov)
LINES = []


def say(*a):
    s = " ".join(str(x) for x in a)
    LINES.append(s)
    print(s)


def bars(asset):
    df = pd.read_csv(os.path.join(OUT, "bars", "%s_15m.csv" % asset.lower()))
    df.index = pd.to_datetime(df["ts_ms"], unit="ms", utc=True)
    df = df[["open", "high", "low", "close", "volume", "taker_buy"]].astype(float)
    return df[~df.index.duplicated()].sort_index()


def grade(df, barrier_atr=None, horizon=None):
    h1 = data.resample(df, "1h")
    atr = data.htf_on_15(df, "1h", ind.atr_wilder(h1))
    unit = ((barrier_atr or CFG["barrier_atr"]) * atr).values
    y, res = labels.triple_barrier(df["open"].values, df["high"].values, df["low"].values, unit, horizon or CFG["horizon"])
    return pd.DataFrame({"y": y, "res": res, "unit": unit, "close": df["close"].values}, index=df.index)


def pct(x):
    return "%.1f%%" % (100.0 * x) if np.isfinite(x) else "n/a"


def main():
    rows = [json.loads(l) for l in gzip.open(os.path.join(OUT, "diag_mo_extract.jsonl.gz"), "rt")]
    summary = {}
    G = {}
    for a in ASSETS:
        df = bars(a)
        G[a] = grade(df)
        g = G[a][(G[a].index >= "2020-01-01") & (G[a]["y"] >= 0)]
        say("\n=== %s: how the 24h question grades on stored bars (barrier %.1f x ATR14(1h), horizon %d bars) ===" %
            (a, CFG["barrier_atr"], CFG["horizon"]))
        say("year   calls   up     down   neither  up-of-decided  median bars to the grade  barrier %% of price")
        for yr, gg in list(g.groupby(g.index.year)) + [("live 11Nov+", g[g.index >= "2026-11-11"])]:
            n = len(gg)
            if not n:
                continue
            up, dn, ne = [(gg["y"] == k).mean() for k in (1, 2, 0)]
            say("%-11s %6d  %s  %s  %s   %s        %4.0f                     %.2f%%" % (
                yr, n, pct(up), pct(dn), pct(ne), pct(up / max(up + dn, 1e-9)), gg["res"].median(),
                100 * (gg["unit"] / gg["close"]).median()))
        allg = g
        summary[a] = {"neither_share_2020_26": float((allg["y"] == 0).mean()),
                      "median_bars_to_grade": float(allg["res"].median()),
                      "share_graded_within_16_bars": float((allg["res"] <= 16).mean())}
        say("graded within 4h (16 bars): %s; within 8h: %s; within 12h: %s" % (
            pct((allg["res"] <= 16).mean()), pct((allg["res"] <= 32).mean()), pct((allg["res"] <= 48).mean())))

    # ---------------------------------------------------------------- live journal
    by = defaultdict(list)
    for r in rows:
        by[r["a"]].append(r)
    for a in ASSETS:
        rs = [r for r in by[a] if r["t"] >= LIVE_FROM]
        g = G[a]
        t = pd.to_datetime([r["t"] for r in rs], utc=True)
        # which bar is the journal's row? try the row's time as the bar's open, and one bar earlier (its close)
        best = None
        for shift in (0, 15, -15, 30):
            ix = g.index.get_indexer(t - pd.Timedelta(minutes=shift))
            mt = np.mean([i >= 0 and abs(g["close"].values[i] - r["p"]) <= 1e-6 * r["p"] for i, r in zip(ix, rs)])
            if best is None or mt > best[0]:
                best = (mt, shift, ix)
        say("(%s: journal time minus %d minutes is the bar's open time; price match %s)" % (a, best[1], pct(best[0])))
        idx = best[2]
        ok = idx >= 0
        y = np.where(ok, g["y"].values[np.clip(idx, 0, None)], -1)
        cl = g["close"].values
        fut = np.array([cl[i + 96] / cl[i] - 1 if (i >= 0 and i + 96 < len(cl)) else np.nan for i in idx])
        say("\n\n=================== %s live: %d journal rows %s .. %s ===================" %
            (a, len(rs), rs[0]["t"], rs[-1]["t"]))
        edge = np.array([r["e"] for r in rs], float)
        up = np.array([r["o"]["up"] for r in rs])
        dn = np.array([r["o"]["down"] for r in rs])
        ne = np.array([r["o"]["neither"] for r in rs])
        dec = y > 0
        say("engine Lead: median |Lead| %.2f pts, 90th pct %.2f, max %.2f; rows at 5+ pts: %d of %d (%s); mean P(neither) said %.3f" % (
            np.median(np.abs(edge)), np.percentile(np.abs(edge), 90), np.abs(edge).max(), (np.abs(edge) >= 5).sum(), len(edge),
            pct((np.abs(edge) >= 5).mean()), ne.mean()))
        say("graded so far: %d rows: up %s, down %s, neither %s; Lead > 0 on %s of rows" % (
            (y >= 0).sum(), pct((y[y >= 0] == 1).mean()), pct((y[y >= 0] == 2).mean()), pct((y[y >= 0] == 0).mean()),
            pct((edge > 0).mean())))
        right = ((edge > 0) & (y == 1)) | ((edge < 0) & (y == 2))
        say("Lead sign right on decided calls: %s of %d   (always-up would be %s)" % (
            pct(right[dec & (edge != 0)].mean()), (dec & (edge != 0)).sum(), pct((y[dec] == 1).mean())))
        for lo, hi in ((0, 1), (1, 2), (2, 3), (3, 5), (5, 99)):
            m = dec & (np.abs(edge) >= lo) & (np.abs(edge) < hi)
            if m.sum():
                say("   |Lead| %d-%d: %5d decided calls, right %s" % (lo, hi, m.sum(), pct(right[m].mean())))
        # calibration: said share of up among up+down vs what happened
        q = up / (up + dn)
        say("calibration (said P(up | decided) -> happened):")
        for lo, hi in ((0, .47), (.47, .49), (.49, .51), (.51, .53), (.53, 1)):
            m = dec & (q >= lo) & (q < hi)
            if m.sum() >= 20:
                say("   said %.2f-%.2f (mean %.3f): %5d calls, up happened %s" % (lo, hi, q[m].mean(), m.sum(), pct((y[m] == 1).mean())))

        # ---- voices
        names = sorted(set(v[0] for r in rs for v in r["v"]))
        V = dict((nme, np.full((len(rs), 4), np.nan)) for nme in names)
        for k, r in enumerate(rs):
            for v in r["v"]:
                V[v[0]][k] = v[1:5]
        say("\nvoices with a say (mean trust > 0), each one's own forecast:")
        say("voice        trust  |up-down| median / 90th   leans up   sign right (barrier)   sign right (price 24h later)   mean |pull|  net pull")
        voters = [v for v in names if np.nanmean(V[v][:, 2]) > 0.001]
        voters.sort(key=lambda v: -np.nanmean(V[v][:, 2]))
        vs = {}
        for v in voters:
            ln = (V[v][:, 0] - V[v][:, 1]) * 100
            nz = np.abs(ln) > 1e-9
            rb = ((ln > 0) & (y == 1)) | ((ln < 0) & (y == 2))
            mb = dec & nz
            m24 = np.isfinite(fut) & nz & (fut != 0)
            r24 = ((ln > 0) & (fut > 0)) | ((ln < 0) & (fut < 0))
            vs[v] = {"trust": float(np.nanmean(V[v][:, 2])), "med_abs_lean": float(np.nanmedian(np.abs(ln))),
                     "leans_up": float((ln[nz] > 0).mean()) if nz.any() else None,
                     "right_barrier": float(rb[mb].mean()) if mb.any() else None, "n_barrier": int(mb.sum()),
                     "right_24h": float(r24[m24].mean()) if m24.any() else None}
            say("%-11s %5.1f%%   %5.2f / %5.2f pts        %6s     %6s of %5d        %6s                       %5.2f       %+5.2f" % (
                v, 100 * np.nanmean(V[v][:, 2]), np.nanmedian(np.abs(ln)), np.nanpercentile(np.abs(ln), 90),
                pct((ln[nz] > 0).mean()) if nz.any() else "silent", pct(rb[mb].mean()) if mb.any() else "n/a", mb.sum(),
                pct(r24[m24].mean()) if m24.any() else "n/a", np.nanmean(np.abs(V[v][:, 3])), np.nanmean(V[v][:, 3])))
        say("up-moves among decided calls: %s; price higher 24h later: %s" % (pct((y[dec] == 1).mean()), pct((fut[np.isfinite(fut)] > 0).mean())))
        # ---- cancel or small?
        L = np.stack([(V[v][:, 0] - V[v][:, 1]) * 100 for v in voters], axis=1)
        T = np.stack([V[v][:, 2] for v in voters], axis=1)
        L = np.nan_to_num(L)
        T = np.nan_to_num(T)
        T = T / np.clip(T.sum(axis=1, keepdims=True), 1e-9, None)
        net = (L * T).sum(axis=1)
        gross = (np.abs(L) * T).sum(axis=1)
        big = np.abs(L).max(axis=1)
        eq = L.mean(axis=1)
        speak = (np.abs(L) > 0.05)
        agree = np.array([max((row[s] > 0).mean(), (row[s] < 0).mean()) if s.any() else np.nan for row, s in zip(L, speak)])
        say("\nsmall forecasts or cancelling? (trust-weighted, voters only; reproduces the Lead: corr with journal Lead %.3f)" % np.corrcoef(net, edge)[0, 1])
        say("   median |net Lead| %.2f pts; median trust-weighted mean of |voice lean| (the Lead if every voice agreed) %.2f pts;"
            " so cancelling removes %s of it" % (np.median(np.abs(net)), np.median(gross), pct(1 - np.median(np.abs(net)) / np.median(gross))))
        say("   rows where even full agreement would reach 5 pts: %s; rows where the single loudest voice reaches 5 pts: %s (10 pts: %s)" % (
            pct((gross >= 5).mean()), pct((big >= 5).mean()), pct((big >= 10).mean())))
        say("   share of speaking voters on the majority side, median: %s; equal-weight Lead: median |.| %.2f pts, at 5+: %s" % (
            pct(np.nanmedian(agree)), np.median(np.abs(eq)), pct((np.abs(eq) >= 5).mean())))
        S = np.sum(L, axis=1)   # what ADDING the voices (independent evidence) would say, upper bound
        say("   if the voters' leans were ADDED instead of averaged (upper bound, treats them as independent): median |sum| %.1f pts, at 5+: %s" % (
            np.median(np.abs(S)), pct((np.abs(S) >= 5).mean())))
        for nme, arr in (("trust-weighted (the engine)", net), ("equal weight", eq), ("sum", S)):
            rr = ((arr > 0) & (y == 1)) | ((arr < 0) & (y == 2))
            m = dec & (arr != 0)
            say("   sign right, %-28s %s of %d" % (nme + ":", pct(rr[m].mean()), m.sum()))
        # trust-weighted without the top voice
        top = voters[0]
        k = voters.index(top)
        T2 = T.copy()
        T2[:, k] = 0
        T2 = T2 / np.clip(T2.sum(axis=1, keepdims=True), 1e-9, None)
        n2 = (L * T2).sum(axis=1)
        rr = ((n2 > 0) & (y == 1)) | ((n2 < 0) & (y == 2))
        m = dec & (n2 != 0)
        say("   sign right without the most trusted voice (%s): %s of %d" % (top, pct(rr[m].mean()), m.sum()))
        # pairwise sign agreement of the main voters
        mainv = voters[:8]
        say("   sign agreement between the most trusted voters (share of rows both speak and agree):")
        for i in range(len(mainv)):
            line = "     %-10s" % mainv[i]
            for j in range(len(mainv)):
                a1, a2 = L[:, voters.index(mainv[i])], L[:, voters.index(mainv[j])]
                m = (np.abs(a1) > 0.05) & (np.abs(a2) > 0.05)
                line += " %4.0f" % (100 * ((a1[m] > 0) == (a2[m] > 0)).mean() if m.sum() else np.nan)
            say(line)
        # ---- by week, the engine and the top voters
        wk = pd.Series(t).dt.strftime("%m-%d").values
        week = pd.Series(t).dt.isocalendar().week.values
        say("\nby ISO week: decided calls, up share, engine sign right, then each main voter's sign right / share leaning up")
        for w in sorted(set(week)):
            mw = (week == w) & dec
            if mw.sum() < 30:
                continue
            line = "   wk%d (%s..): n %4d up %s engine %s |" % (w, wk[week == w][0], mw.sum(), pct((y[mw] == 1).mean()),
                                                              pct(right[mw & (edge != 0)].mean()))
            for v in voters[:6]:
                ln = L[:, voters.index(v)]
                m = mw & (np.abs(ln) > 1e-9)
                rb = ((ln > 0) & (y == 1)) | ((ln < 0) & (y == 2))
                line += " %s %s/%s" % (v, pct(rb[m].mean()) if m.sum() else "-", pct((ln[m] > 0).mean()) if m.sum() else "-")
            say(line)

        # ---- cards (the page's cards: lean = mean of the card's voices' up-down)
        say("\ncards with trust (lean sign graded two ways):")
        say("card                                       trust   leans up   right (barrier)   right (price 24h later)   median |lean|")
        cards = {}
        CA = dict((nme, np.full((len(rs), 3), np.nan)) for nme in set(c[0] for r in rs for c in r["c"]))
        for k, r in enumerate(rs):
            for c in r["c"]:
                CA[c[0]][k] = [np.nan if x is None else x for x in c[1:4]]
        for nme in sorted(CA, key=lambda q: -np.nan_to_num(np.nanmean(CA[q][:, 1]))):
            arr = CA[nme]
            tr = np.nanmean(arr[:, 1])
            if not tr > 0.001:
                continue
            ln = np.nan_to_num(arr[:, 0])
            nz = np.abs(ln) > 1e-9
            rb = ((ln > 0) & (y == 1)) | ((ln < 0) & (y == 2))
            r24 = ((ln > 0) & (fut > 0)) | ((ln < 0) & (fut < 0))
            mb, m24 = dec & nz, np.isfinite(fut) & nz
            cards[nme] = {"trust": float(tr), "leans_up": float((ln[nz] > 0).mean()), "right_barrier": float(rb[mb].mean()),
                          "right_24h": float(r24[m24].mean()), "n": int(mb.sum())}
            say("%-42s %5.1f%%   %6s    %6s of %5d   %6s                  %.2f" % (
                nme[:42], 100 * tr, pct((ln[nz] > 0).mean()), pct(rb[mb].mean()), mb.sum(), pct(r24[m24].mean()), np.nanmedian(np.abs(ln))))
        summary[a].update({"live_rows": len(rs), "median_abs_lead": float(np.median(np.abs(edge))),
                           "rows_at_5": int((np.abs(edge) >= 5).sum()), "lead_right": float(right[dec & (edge != 0)].mean()),
                           "up_share_decided": float((y[dec] == 1).mean()), "voices": vs, "cards": cards,
                           "median_gross": float(np.median(gross)), "median_net": float(np.median(np.abs(net)))})

    # ---------------------------------------------------------------- H130's joined setups: the Lead by year
    say("\n\n=== H130 joined setups (history replay): |Lead| at the opening by year ===")
    for a in ("XAUUSD", "XAGUSD"):
        p = os.path.join(ROOT, "research", "out", "h130_metals_members", "trades_trail_%s.csv" % a)
        if not os.path.exists(p):
            continue
        d = pd.read_csv(p)
        d["yr"] = pd.to_datetime(d["t_in_ms"], unit="ms").dt.year
        say("%s: year  setups  median |lead_dir|  90th pct  at 5+   lead_dir>0 share   mean R when lead_dir>=5 / <5" % a)
        for yr, gg in d.groupby("yr"):
            al = gg["lead_dir"].abs()
            hi, lo = gg[gg["lead_dir"] >= 5]["r_mult"], gg[gg["lead_dir"] < 5]["r_mult"]
            say("   %d  %5d   %5.2f            %5.2f    %4d    %s     %+.2f (n %d) / %+.2f" % (
                yr, len(gg), al.median(), al.quantile(.9), (gg["lead_dir"] >= 5).sum(), pct((gg["lead_dir"] > 0).mean()),
                hi.mean() if len(hi) else float("nan"), len(hi), lo.mean()))

    with open(os.path.join(OUT, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)


if __name__ == "__main__":
    main()
