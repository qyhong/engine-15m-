# -*- coding: utf-8 -*-
"""H168, the history check: is the FX regime card's label "correct" more often than two naive guesses, and does its
0-100 score mean anything? Registered in research/HYPOTHESES.md (H168, 10 Dec 2026) before any number was computed;
every constant is the registration's (engine15/fx_regime.py holds the rule). Research only: it reads the six pairs'
stored 15m bars and writes research/out/h168_fx_regime/{results.json, report.md}. Light: seconds.

    py -3 -X utf8 research/h168_fx_regime.py [bars folder]

The bars folder defaults to data/fx_majors (the forward books' store), else research/out/h166_fx_majors/data.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine15 import data, fx_regime  # noqa: E402
from engine15.config import CFG  # noqa: E402

OUT = os.path.join(ROOT, "research", "out", "h168_fx_regime")
PAIRS = tuple(CFG["fx_majors"]["pairs"])
FROM_DAY = "2020-01-01"            # registered: every daily bar from here that has a label and a closed bar D+20
BLOCK = 20                         # registered: bootstrap blocks of 20 consecutive daily bars (dates), same for all pairs
DRAWS, SEED = 2000, 7              # registered
TRENDS = fx_regime.TRENDS
BUCKETS = ((0, 24), (25, 49), (50, 74), (75, 100))


def bars_dir(argv):
    if len(argv) > 1:
        return argv[1]
    for d in (os.path.join(ROOT, "data", "fx_majors"), os.path.join(ROOT, "research", "out", "h166_fx_majors", "data")):
        if all(os.path.exists(os.path.join(d, "%s_15m.csv" % p.lower())) for p in PAIRS):
            return d
    sys.exit("no bars: give the folder that holds <pair>_15m.csv for the six pairs")


def sample(folder):
    """Every graded call of every pair -> one frame: pair, day, trend, vol, score, real, persist, ok, ok_p, ok_vol."""
    parts, span = [], {}
    for p in PAIRS:
        df = data.load(p, os.path.join(folder, "%s_15m.csv" % p.lower()))
        g = fx_regime.grade_table(fx_regime.daily_table(df))
        g = g[(g.index >= pd.Timestamp(FROM_DAY, tz="UTC")) & g["trend"].notna() & g["real"].notna() & g["persist"].notna()]
        span[p] = {"bars_first": str(df.index[0]), "bars_last": str(df.index[-1]), "calls": int(len(g))}
        parts.append(pd.DataFrame({"pair": p, "day": [str(t)[:10] for t in g.index], "trend": g["trend"].values,
                                   "vol": g["vol"].values, "score": g["score"].values.astype(int),
                                   "real": g["real"].values, "persist": g["persist"].values,
                                   "real_vol": g["real_vol"].values,
                                   "ok": (g["trend"].values == g["real"].values),
                                   "ok_p": (g["persist"].values == g["real"].values)}))
    return pd.concat(parts, ignore_index=True), span


def point(d):
    """Accuracy of the card and of both baselines on one set of calls (%, and the base-rate class)."""
    n = len(d)
    if not n:
        return {"calls": 0}
    counts = dict((t, int((d["real"] == t).sum())) for t in TRENDS)
    base = max(TRENDS, key=lambda t: counts[t])
    return {"calls": int(n), "correct_pct": round(100.0 * d["ok"].mean(), 2),
            "persistence_pct": round(100.0 * d["ok_p"].mean(), 2),
            "base_rate_pct": round(100.0 * counts[base] / n, 2), "base_rate_class": base,
            "realised_share_pct": dict((t, round(100.0 * counts[t] / n, 2)) for t in TRENDS),
            "label_share_pct": dict((t, round(100.0 * float((d["trend"] == t).mean()), 2)) for t in TRENDS)}


def bootstrap(d):
    """The registered block bootstrap over time. -> intervals (2.5th, 97.5th percentile, in points) of:
    card - persistence, card - base rate (class re-chosen in every draw), score >= 50 minus score < 50."""
    days = np.array(sorted(d["day"].unique()))
    block_of = dict((day, i // BLOCK) for i, day in enumerate(days))
    b = d["day"].map(block_of).values
    nb = int(b.max()) + 1
    hi = (d["score"].values >= 50)
    cols = {"n": np.ones(len(d)), "ok": d["ok"].values.astype(float), "ok_p": d["ok_p"].values.astype(float),
            "n_hi": hi.astype(float), "ok_hi": (hi & d["ok"].values).astype(float),
            "n_lo": (~hi).astype(float), "ok_lo": (~hi & d["ok"].values).astype(float)}
    for t in TRENDS:
        cols["real_" + t] = (d["real"].values == t).astype(float)
    tab = dict((k, np.bincount(b, weights=v, minlength=nb)) for k, v in cols.items())
    rng = np.random.RandomState(SEED)
    dp, dbase, dscore = [], [], []
    for _ in range(DRAWS):
        pick = rng.randint(0, nb, nb)
        s = dict((k, float(v[pick].sum())) for k, v in tab.items())
        if not s["n"]:
            continue
        acc = s["ok"] / s["n"]
        dp.append(acc - s["ok_p"] / s["n"])
        dbase.append(acc - max(s["real_" + t] for t in TRENDS) / s["n"])
        if s["n_hi"] and s["n_lo"]:
            dscore.append(s["ok_hi"] / s["n_hi"] - s["ok_lo"] / s["n_lo"])
    iv = lambda x: [round(100.0 * float(np.percentile(x, 2.5)), 2), round(100.0 * float(np.percentile(x, 97.5)), 2)]   # noqa: E731
    return {"blocks": nb, "draws": DRAWS, "seed": SEED, "card_minus_persistence_pts": iv(dp),
            "card_minus_base_rate_pts": iv(dbase), "score_hi_minus_lo_pts": iv(dscore) if dscore else None}


def run(argv):
    os.makedirs(OUT, exist_ok=True)
    folder = bars_dir(argv)
    d, span = sample(folder)
    allp = point(d)
    days = sorted(d["day"].unique())
    mid = str((pd.Timestamp(days[0]) + (pd.Timestamp(days[-1]) - pd.Timestamp(days[0])) / 2).date())
    h1, h2 = point(d[d["day"] < mid]), point(d[d["day"] >= mid])
    bs = bootstrap(d)
    hi, lo = d[d["score"] >= 50], d[d["score"] < 50]
    score = {"at_or_above_50": {"calls": int(len(hi)), "correct_pct": round(100.0 * hi["ok"].mean(), 2) if len(hi) else None},
             "below_50": {"calls": int(len(lo)), "correct_pct": round(100.0 * lo["ok"].mean(), 2) if len(lo) else None},
             "buckets": [{"score": "%d-%d" % (a, b), "calls": int(((d["score"] >= a) & (d["score"] <= b)).sum()),
                          "correct_pct": (round(100.0 * d[(d["score"] >= a) & (d["score"] <= b)]["ok"].mean(), 2)
                                          if ((d["score"] >= a) & (d["score"] <= b)).any() else None)}
                         for a, b in BUCKETS]}
    by_label = dict((t, {"calls": int((d["trend"] == t).sum()),
                         "correct_pct": round(100.0 * d[d["trend"] == t]["ok"].mean(), 2) if (d["trend"] == t).any() else None,
                         "realised": dict((r, int(((d["trend"] == t) & (d["real"] == r)).sum())) for r in TRENDS)})
                    for t in TRENDS)
    dv = d[d["vol"].notna() & d["real_vol"].notna()]
    vol = {"calls": int(len(dv)), "correct_pct": round(100.0 * float((dv["vol"] == dv["real_vol"]).mean()), 2),
           "realised_high_pct": round(100.0 * float((dv["real_vol"] == "high").mean()), 2),
           "note": "descriptive: the call is today's reading said again; no pass bar"}
    legs = {"1_low_end_of_card_minus_persistence_above_0": bs["card_minus_persistence_pts"][0] > 0,
            "2_low_end_of_card_minus_base_rate_above_0": bs["card_minus_base_rate_pts"][0] > 0,
            "3_above_both_baselines_in_each_half": all(
                h["correct_pct"] > h["persistence_pct"] and h["correct_pct"] > h["base_rate_pct"] for h in (h1, h2))}
    informative = bool(bs["score_hi_minus_lo_pts"] and bs["score_hi_minus_lo_pts"][0] > 0)
    res = {"registered": "H168, research/HYPOTHESES.md", "version": CFG["version"], "bars_folder": folder,
           "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "horizon_daily_bars": fx_regime.HORIZON,
           "pairs": dict((p, dict(span[p], **point(d[d["pair"] == p]))) for p in PAIRS),
           "all": allp, "halves": {"split_day": mid, "first": h1, "second": h2}, "bootstrap": bs, "legs": legs,
           "score": score, "by_label": by_label, "vol_label": vol,
           "summary": {"passes": bool(all(legs.values())), "calls": allp["calls"], "correct_pct": allp["correct_pct"],
                       "persistence_pct": allp["persistence_pct"], "base_rate_pct": allp["base_rate_pct"],
                       "base_rate_class": allp["base_rate_class"], "score_informative": informative,
                       "window": [days[0], days[-1]]}}
    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    report(res)
    print(json.dumps(res["summary"]), json.dumps(legs))


def report(r):
    s, a, bs = r["summary"], r["all"], r["bootstrap"]
    L = ["# H168: the FX regime card on history (is the label correct, does the score mean anything?)", "",
         "Engine %s. Calls on daily bars %s to %s (each graded on its next %d daily bars), six pairs pooled: %d calls."
         % (r["version"], s["window"][0], s["window"][1], r["horizon_daily_bars"], s["calls"]),
         "Rule and constants: research/HYPOTHESES.md H168, engine15/fx_regime.py. Nothing was tuned.", "",
         "**Result: %s.**" % ("PASSES on history (all three legs)" if s["passes"] else "does NOT pass"), "",
         "| | Calls | Card correct % | Persistence % | Base rate % (class) |", "|---|---|---|---|---|"]
    rows = [("All", a), ("First half (before %s)" % r["halves"]["split_day"], r["halves"]["first"]),
            ("Second half", r["halves"]["second"])] + [(p, v) for p, v in r["pairs"].items()]
    for name, v in rows:
        L.append("| %s | %d | %.2f | %.2f | %.2f (%s) |" % (name, v["calls"], v["correct_pct"], v["persistence_pct"],
                                                            v["base_rate_pct"], v["base_rate_class"]))
    L += ["", "Block bootstrap (%d blocks of 20 daily bars, %d draws, seed %d), 95%% intervals in points:"
          % (bs["blocks"], bs["draws"], bs["seed"]),
          "- card minus persistence: %+.2f to %+.2f" % tuple(bs["card_minus_persistence_pts"]),
          "- card minus base rate: %+.2f to %+.2f" % tuple(bs["card_minus_base_rate_pts"]), "", "Legs:"]
    L += ["- %s: %s" % (k, "yes" if v else "no") for k, v in r["legs"].items()]
    sc = r["score"]
    L += ["", "## The score", "",
          "Calls scored 50 or more: %d, correct %s%%. Below 50: %d, correct %s%%. Difference, 95%% interval: %s points. "
          "**Score informative: %s.**" % (sc["at_or_above_50"]["calls"], sc["at_or_above_50"]["correct_pct"],
                                         sc["below_50"]["calls"], sc["below_50"]["correct_pct"],
                                         "n/a" if not bs["score_hi_minus_lo_pts"] else "%+.2f to %+.2f" % tuple(bs["score_hi_minus_lo_pts"]),
                                         "yes" if s["score_informative"] else "no"), "",
          "| Score | Calls | Correct % |", "|---|---|---|"]
    L += ["| %s | %d | %s |" % (b["score"], b["calls"], b["correct_pct"]) for b in sc["buckets"]]
    L += ["", "## What each label was followed by", "", "| Label | Calls | Correct % | then up | then down | then range |",
          "|---|---|---|---|---|---|"]
    for t, v in r["by_label"].items():
        L.append("| %s | %d | %s | %d | %d | %d |" % (t, v["calls"], v["correct_pct"], v["realised"]["up"],
                                                      v["realised"]["down"], v["realised"]["range"]))
    L += ["", "Labels given: %s. Realised: %s." % (
        ", ".join("%s %.1f%%" % kv for kv in a["label_share_pct"].items()),
        ", ".join("%s %.1f%%" % kv for kv in a["realised_share_pct"].items())),
          "", "## The vol label (descriptive, no pass bar)", "",
          "%d calls, correct %.2f%%; realised high on %.2f%% of them. %s." % (
              r["vol_label"]["calls"], r["vol_label"]["correct_pct"], r["vol_label"]["realised_high_pct"],
              r["vol_label"]["note"]),
          "", "History can reject, never prove. A pass would not be a proven edge; a fail does not stop the card from "
          "being shown with its record. Nothing here changes a book, a vote or anything members see."]
    with open(os.path.join(OUT, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    run(sys.argv)
