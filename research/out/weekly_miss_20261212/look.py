# -*- coding: utf-8 -*-
"""Post-mortem of the week to 12 Dec 2026: were the strong calls wrong by bad luck or by a fault? Descriptive, no verdict, read only.
   py -3 -X utf8 look.py <slim.jsonl.gz>     (slim = time, coin, price, odds, edge, votes cut from the live journal)"""
import gzip, json, sys, collections, datetime as dt
R = collections.defaultdict(list)
for l in gzip.open(sys.argv[1], "rt"):
    e = json.loads(l); e["d"] = dt.datetime.strptime(e["t"], "%Y-%m-%d %H:%M"); R[e["a"]].append(e)
for a in R: R[a].sort(key=lambda e: e["d"])
end = max(R["BTCUSDT"][-1]["d"], R["ETHUSDT"][-1]["d"])
def ret24(a):
    m = {e["d"]: e["p"] for e in R[a]}
    for e in R[a]:
        f = m.get(e["d"] + dt.timedelta(hours=24)); e["r"] = None if f is None else 100 * (f / e["p"] - 1)
for a in R: ret24(a)
for a in ("BTCUSDT", "ETHUSDT", "WTI", "BRENT"):
    print("\n==", a, "by day: price, mean Lead, share of steps short-leaning, strong (|Lead|>=5) calls n / right on 24h sign")
    by = collections.OrderedDict()
    for e in R[a]: by.setdefault(e["t"][:10], []).append(e)
    for d, es in list(by.items())[-16:]:
        st = [e for e in es if abs(e["e"]) >= 5 and e["r"] is not None]
        ok = sum((e["e"] > 0) == (e["r"] > 0) for e in st)
        print(d, "%9.2f" % es[-1]["p"], "lead %+5.1f (min %+5.1f max %+5.1f)" % (sum(e["e"] for e in es) / len(es), min(e["e"] for e in es), max(e["e"] for e in es)),
              "strong %3d up %3d right %3d" % (len(st), sum(e["e"] > 0 for e in st), ok), es[-1]["rg"])
    # independent episodes: runs of strong calls on one side, gap > 24h or side change starts a new one
    ep = []
    for e in R[a]:
        if abs(e["e"]) < 5 or e["r"] is None: continue
        s = e["e"] > 0
        if ep and ep[-1]["s"] == s and (e["d"] - ep[-1]["last"]).total_seconds() <= 86400: ep[-1]["last"] = e["d"]; ep[-1]["n"] += 1; ep[-1]["ok"] += s == (e["r"] > 0)
        else: ep.append({"s": s, "start": e["d"], "last": e["d"], "n": 1, "ok": int(s == (e["r"] > 0))})
    print("episodes:", [("UP" if x["s"] else "DOWN", x["start"].strftime("%d %b %H:%M"), x["n"], "%d%%" % (100 * x["ok"] / x["n"])) for x in ep])
print("\n== which votes pushed the strong calls, and the Lead before and after the 8 Dec centring (v5.2.17, 11:35 UTC)")
D = lambda s: dt.datetime.strptime(s, "%Y-%m-%d %H:%M")
def span(a, lo, hi): return [e for e in R[a] if D(lo) <= e["d"] < D(hi)]
for a in ("BTCUSDT", "ETHUSDT"):
    for nm, lo, hi in (("crash 3 Dec to the low", "2026-12-03 00:00", "2026-12-05 12:00"), ("bounce after the low", "2026-12-05 12:00", "2026-12-08 11:45")):
        es = [e for e in span(a, lo, hi) if abs(e["e"]) >= 5 and e["r"] is not None]
        if not es: continue
        v = collections.defaultdict(float)
        for e in es:
            for k, x in e["v"].items(): v[k] += (x[0] or 0) / len(es)
        print(a, nm, "strong", len(es), "right %.0f%%" % (100 * sum((e["e"] > 0) == (e["r"] > 0) for e in es) / len(es)), "mean 24h move %+.1f%%" % (sum(e["r"] for e in es) / len(es)),
              "pulls", sorted(((k, round(x, 2)) for k, x in v.items() if abs(x) > .15), key=lambda x: x[1]))
    b, c = span(a, "2026-12-06 11:45", "2026-12-08 11:45"), span(a, "2026-12-08 11:45", "2026-12-10 11:45")
    for nm, es in (("2 days before", b), ("2 days after", c), ("since", span(a, "2026-12-08 11:45", "2027-01-01 00:00"))):
        print(a, nm, "mean Lead %+.2f" % (sum(e["e"] for e in es) / len(es)), "share |Lead|>=5: %.0f%%" % (100 * sum(abs(e["e"]) >= 5 for e in es) / len(es)), "n", len(es))
    w = [e for e in R[a] if e["r"] is not None and e["d"] >= end - dt.timedelta(days=8)]
    s = [e for e in w if abs(e["e"]) >= 5]; m = [e for e in R[a] if e["r"] is not None and e["d"] >= end - dt.timedelta(days=31) and abs(e["e"]) >= 5]
    print(a, "AS PUBLISHED: week strong %d right %.0f%% | 30 days strong %d right %.0f%%" % (len(s), 100 * sum((e["e"] > 0) == (e["r"] > 0) for e in s) / max(len(s), 1), len(m), 100 * sum((e["e"] > 0) == (e["r"] > 0) for e in m) / len(m)))
    lows = min(R[a][-1000:], key=lambda e: e["p"]); hi = max((e for e in R[a] if e["d"] > lows["d"]), key=lambda e: e["p"])
    print(a, "low", lows["t"], lows["p"], "high after", hi["t"], hi["p"], "bounce %+.1f%%" % (100 * (hi["p"] / lows["p"] - 1)))
