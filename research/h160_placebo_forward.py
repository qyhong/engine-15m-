# -*- coding: utf-8 -*-
"""H160 (registered 9 Dec 2026, 13:07 UTC): the placebo family on the forward window. READ ONLY towards the engine; it
writes only its own draws and results into --out. The spec is research/HYPOTHESES.md "## H160" (lines 9568 to 9616 on
12 Dec 2026); the designs, the statistic and the p-values are research/queue/placebo.py's, called unchanged.

    cd /data/mind15 && nice -n 19 /data/venv/bin/python research/h160_placebo_forward.py --gate
    ... --study H84 --out /data/research_scratch/h160 [--max-minutes 60]      (resumable: run it again to go on)

What differs from the history run, as registered (9583-9592): the window (from each book's first live bar to the study's
end), the inputs (odds, higher-timeframe bias, tide, shock flag and release guard from the journal as the engine had them
at each close; the stop unit and the targets from the evidence store) and the seeds.

A study whose date has not come is refused: no draw and no statistic on a forward row. --gate may be run at any time: it
prints only how many of the live book's closed trades the engine's own shadows.run gives back on those inputs (98% needed
in every market; a market below is left out and named; BTC or ETH below: "cannot be run as registered").

About the gate on 12 Dec 2026: every market gives 100% for entries since 22 Nov 2026 12:00. In the first days (11 to 14
Nov) gold, silver, WTI and Brent differ on 1 to 2 trades each, so a market with few trades (WTI) may stay below 98%.
"""
import argparse
import json
import os
import re
import sys
import time

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if os.path.isfile(globals().get("__file__") or "") else os.getcwd()
for _p in (os.path.join(ROOT, "research", "queue"), os.path.join(ROOT, "research"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import forward_reads_h153 as fr  # noqa: E402
import placebo as P  # noqa: E402
from engine15 import data, evcache, labels, shadows  # noqa: E402
from engine15.config import CFG  # noqa: E402

SEEDS = {"H80": 2026120980, "H81b": 2026120981, "H82b": 2026120982, "H83": 2026120983, "H84": 2026120984,
         "H85": 2026120985, "H86": 2026120986}                       # 9592
BOOK = {"H83": "b_trend30", "H84": "b_wait_stop"}                    # the real book; b_targets for the others
BAR_P, HINT_P, GATE = 0.0071, 0.05, 0.98                             # 9603-9605, 9589
NOT_ON_HISTORY = ("H80", "H82b", "H83", "H85")                       # 9571-9574; H84's history result was never found
BATCH = 100
_RX = (re.compile(r'"odds": \{"up": ([-\d.]+), "down": ([-\d.]+), "neither": ([-\d.]+)\}'), re.compile(r'"risk": \{"high": (\w+)'),
       re.compile(r'"htf_bias": (-?\d+)'), re.compile(r'"tide": (-?[\d.]+(?:e-?\d+)?)'), re.compile(r'"release_soon": (\w+)'))


def log(text):
    print(time.strftime("%H:%M:%S ", time.gmtime()) + text, flush=True)


# =====================================================================================
# the window's inputs
# =====================================================================================
def journal_inputs(folder):
    """{asset: {bar's open time in ms: (up, down, neither, shock, bias, tide, guard)}} from every journal line."""
    out = {}
    for _d, path in fr.day_files(folder, "2026-11-10"):
        with fr.open_day(path) as fh:
            for line in fh:
                a, t = fr._ASSET.search(line[:300]), fr._TIME.search(line[:300])
                if not a or not t:
                    continue
                o, h, b, td, g = [rx.search(line) for rx in _RX]
                out.setdefault(a.group(1), {})[fr.ms(t.group(1)) - fr.BAR] = (
                    tuple(float(o.group(k)) for k in (1, 2, 3)) if o else (np.nan,) * 3) + (
                    bool(h and h.group(1) == "true"), float(b.group(1)) if b else 0.0, float(td.group(1)) if td else 0.0,
                    bool(g and g.group(1) == "true"))
    return out


def context(asset, ev, px, times, J, start_ms, end_ms):
    """placebo.market_ctx on one market's forward window: the journal's inputs over the store's, the window [start, end)."""
    n = int(np.searchsorted(data.to_ms(times), end_ms))
    ev, times = ev.iloc[:n], times[:n]
    px = dict((k, np.asarray(v, float)[:n]) for k, v in px.items())
    tms = np.asarray(data.to_ms(times), dtype="int64")
    odds, shock, bias, tide, guard = np.full((n, 3), np.nan), np.zeros(n, bool), np.zeros(n), np.zeros(n), np.zeros(n, bool)
    for i, t in enumerate(tms):
        r = J.get(int(t))
        if r is not None:
            odds[i, labels.UP], odds[i, labels.DOWN], odds[i, labels.NEITHER] = r[:3]
            shock[i], bias[i], tide[i], guard[i] = r[3:]
    ctx = P.market_ctx({"times": times, "odds": {asset: odds}, "birth_idx": 1, "ev": {asset: ev}, "px": {asset: px},
                        "cfg": dict(CFG)}, asset)
    ctx["inp"] = dict(ctx["inp"], odds=odds, shock=shock, bias=bias, tide=tide, guard=guard)
    ctx["lo"], ctx["mid"] = int(np.searchsorted(tms, start_ms)), n - 1                        # one window, no halves (9594)
    return ctx


def load(asset, start_ms):
    """The evidence store's rows and the stored bars of one market, from 60 days before the window. -> (ev, px, times)"""
    st = evcache.AssetStore(os.path.join(evcache.CACHE_DIR, fr.GROUP_OF[asset], asset))
    if not st.load():
        raise RuntimeError("no evidence store for %s (run this on the box)" % asset)
    t = np.asarray(st.times_ms(), dtype="int64")
    full, k = pd.DatetimeIndex(pd.to_datetime(t, unit="ms", utc=True)), int(np.searchsorted(t, start_ms - 60 * fr.DAY))
    times = full[k:]
    b = data.load(asset).reindex(times)
    return st.frame(full).iloc[k:].copy(), dict((k, b[k].values.astype(float)) for k in ("open", "high", "low", "close")), times


def gate(ctx, study, live):
    """The engine's shadows.run on these inputs against the live book's closed trades (entry bar and side). -> (trades both
    have, the live book's, the replay's)"""
    tr = P.run_book(ctx, shadows.CHALLENGERS[BOOK.get(study, "b_targets")]["rule"])["trades"]
    mine = set((int(ctx["tms"][int(t.i_in)]), int(t.side)) for t in tr.itertuples())
    theirs = set((t["t_in"], t["side"]) for t in live)
    return len(mine & theirs), len(theirs), len(mine)


def gated(study, ctxs, live):
    """-> (the contexts that pass, {market: "97 of 100 (97.0%)" for those left out}, the full record)"""
    rec, out = {}, {}
    for a, ctx in ctxs.items():
        both, n, m = gate(ctx, study, live[a])
        rec[a] = {"matched": both, "live": n, "replayed": m, "ok": bool(n and both >= GATE * max(n, m))}
        if not rec[a]["ok"]:
            out[a] = "%d of %d" % (both, max(n, m))
    return dict((a, c) for a, c in ctxs.items() if a not in out), out, rec


# =====================================================================================
# the draws
# =====================================================================================
def groups_of(ctxs):
    return [(g, [a for a in aa if a in ctxs]) for g, aa in P.GROUPS if any(a in ctxs for a in aa)]


def prepare(study, ctxs):
    """The real book's statistics (placebo.real_books_for, with its own gates) and, for H81b / H82b, the outcome tables."""
    P.STUDIES[study] = dict(P.STUDIES[study], seed=SEEDS[study])
    groups, real, recs = groups_of(ctxs), {}, {}
    for g, aa in groups:
        mine = dict((a, ctxs[a]) for a in aa)
        real.update(P.real_books_for(study, mine, {}))
        if P.STUDIES[study]["kind"] == "causal":
            recs[g] = {"markets": dict((a, P.causal_outcomes(study, mine[a])) for a in aa)}
    return groups, dict((a, r["real"]) for a, r in real.items()), real, P.causal_concat(recs, groups) if recs else None


def draws(study, ctxs, groups, D, k0, k1):
    """Draws k0 .. k1-1 -> an array (draws, markets, statistics); a market left out stays NaN."""
    S = np.full((k1 - k0, len(P.MARKETS), P.NSTAT), np.nan)
    for k in range(k0, k1):
        if D is not None:
            S[k - k0] = P.causal_draw(study, D, k, SEEDS[study])["main"]
            continue
        for g, aa in groups:
            gi = [x for x, _a in P.GROUPS].index(g)
            for a, r in P.book_draw(study, dict((a, ctxs[a]) for a in aa), k, gi).items():
                S[k - k0, P.MARKETS.index(a)] = r["s"]
    return S


def words(p_upper, p_lower):
    """The conclusion, 9604 to 9606."""
    if p_upper <= BAR_P:
        w = "the real book IS distinguishable from its placebo forward at p = %.4f" % p_upper
    elif p_upper <= HINT_P:
        w = "a hint only, one of seven, at p = %.4f" % p_upper
    else:
        w = "NOT distinguishable forward at p = %.4f" % p_upper
    return w + ("; worse than its placebo (lower-tail p = %.4f)" % p_lower if p_lower <= HINT_P else "")


def summary(study, real, S):
    s = P.summarise_draws(study, real, S, {})
    c = s["cells"]["pooled_all"]["mean_r"]
    return dict(s, verdict=words(c["p_upper"], c["p_lower"]))


def inputs(src, study, end_ms):
    """{market: context} of a study's window that ends at end_ms, and the live book's trades closed inside it."""
    book, J = BOOK.get(study, "b_targets"), journal_inputs(src.journal_dir)
    ctxs, live = {}, {}
    for a in fr.MARKETS:
        start = src.first_bar(book, a)
        if start is None:
            raise RuntimeError("no first live bar of %s on %s in the state" % (book, a))
        ev, px, times = load(a, start)
        ctxs[a] = context(a, ev, px, times, J.get(a, {}), start, end_ms)
        live[a] = [t for t in src.trades(book, [a]) if t["t_out"] < end_ms]
    return ctxs, live


def run(src, study, out, minutes):
    cut, why = fr.h160_gate(src)[study]
    if why:
        print("%s: not due (%s), %s" % ((study,) + why))
        return None
    ctxs, live = inputs(src, study, cut)
    ctxs, left, rec = gated(study, ctxs, live)
    for a, t in left.items():
        log("%s left out: the replay gives back %s of its trades (98%% needed)" % (a, t))
    if any(a in left for a in fr.CRYPTO):
        print("%s: cannot be run as registered (the gate failed on %s)" % (study, ", ".join(a for a in fr.CRYPTO if a in left)))
        return None
    groups, real, full, D = prepare(study, ctxs)
    N, folder, t0 = P.STUDIES[study]["draws"], os.path.join(out, study), time.time()
    os.makedirs(folder, exist_ok=True)
    tag = "%s|%s|%d|%d|%s" % (study, fr.utc(cut), SEEDS[study], N, ",".join(ctxs))
    size, parts = BATCH if D is None else 5000, []
    for k0 in range(0, N, size):
        p, k1 = os.path.join(folder, "draws_%06d.npz" % k0), min(N, k0 + size)
        if os.path.exists(p):
            z = np.load(p)
            if str(z["tag"]) != tag:
                raise RuntimeError("%s is from another window: use an empty --out folder" % p)
            parts.append(z["S"])
            continue
        if time.time() - t0 > 60.0 * minutes:
            print("%s: %d of %d draws done; run it again to go on" % (study, k0, N))
            return None
        S = draws(study, ctxs, groups, D, k0, k1)
        np.savez(p + ".tmp.npz", tag=tag, S=S)
        os.replace(p + ".tmp.npz", p)
        parts.append(S)
    res = summary(study, full, np.concatenate(parts))
    res.update(study=study, window_end=fr.utc(cut), seed=SEEDS[study], draws=N, gate=rec, left_out=left)
    with open(os.path.join(folder, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, default=float)
    c = res["cells"]["pooled_all"]
    print("%s, window to %s UTC, %d trades, %d draws. Left out: %s" % (study, fr.utc(cut), c["real"]["trades"], res["draws_used"],
                                                                     ", ".join(left) or "none"))
    print("real %+.4fR a trade; placebo median %+.4fR (5%% to 95%%: %+.4f to %+.4f)" % (
        c["real"]["mean_r"], c["mean_r"]["q50"], c["mean_r"]["q05"], c["mean_r"]["q95"]))
    for s in ("vault_all", "others_all"):
        print("  description, %s: real %+.4fR, p %.4f" % ({"vault_all": "BTC and ETH", "others_all": "the other six"}[s],
                                                        res["cells"][s]["real"]["mean_r"], res["cells"][s]["mean_r"]["p_upper"]))
    print("VERDICT: " + res["verdict"])
    if study in NOT_ON_HISTORY and res["verdict"].startswith("NOT"):
        print("Not distinguishable on history and not forward: said twice now, this part adds nothing measurable.")      # 9607
    return res


def show_gate(src):
    """The share of live trades the replay gives back, per book and market. No result of any trade."""
    for study in ("H80", "H83", "H84"):
        ctxs, live = inputs(src, study, src.now)
        _ok, _left, rec = gated(study, ctxs, live)
        print("%s: %s" % (BOOK.get(study, "b_targets"), ", ".join("%s %d of %d%s" % (
            a, r["matched"], max(r["live"], r["replayed"]), "" if r["ok"] else " (below 98%)") for a, r in rec.items())))


def main(argv=None):
    ap = argparse.ArgumentParser(description="H160: the placebo family forward (never before a study's date)")
    ap.add_argument("--study", choices=sorted(SEEDS))
    ap.add_argument("--gate", action="store_true", help="only check that the replay gives the live trades back")
    ap.add_argument("--out", help="folder for the draws and the results (outside the engine's own folders)")
    ap.add_argument("--max-minutes", type=float, default=60.0)
    ap.add_argument("--live-dir")
    ap.add_argument("--state")
    ap.add_argument("--journal")
    a = ap.parse_args(argv)
    src = fr.Src(ROOT, a.live_dir, a.state, a.journal)
    if a.gate:
        show_gate(src)
        return 0
    if not a.study or not a.out:
        ap.error("give --gate, or --study and --out")
    run(src, a.study, a.out, a.max_minutes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
