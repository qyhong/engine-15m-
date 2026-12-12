"""By hand, on the box: build the reading caches of the markets that are CLOSED, after a deploy that changed a file which
signs the cache (evcache.code_signature). It does what live.step_group would do at their next open (same bars, live reads,
cfg and evcache.update), so the reopening step is not held up for minutes. It decides nothing and writes only
data/evcache/<group>/. First used on 12 Dec 2026 (v5.2.23: metals 366 s, fx 154, index 23, energy 285).

Only while those markets are closed (the weekend): a group whose last bar is under 3 hours old is left alone. Never crypto:
the live engine builds that one itself. As root, outside the 15 minutes around 00/04/08/12/16/20 UTC:
    sudo -u mind15 env ENGINE15_ESTATE=/data/estate OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 nice -n 19 ionice -c3 \\
        /data/venv/bin/python -W ignore -u /data/mind15/tools/server/prebuild_caches.py [group ...]
"""
import sys
import time

import pandas as pd

sys.path.insert(0, "/data/mind15")
from engine15 import data, evcache, livefeeds, live
from engine15.config import CFG, voting_for

for g, assets in CFG["universes"]:
    if g == "crypto" or (len(sys.argv) > 1 and g not in sys.argv[1:]):
        continue
    t0 = time.time()
    bars = dict((a, data.load(a)) for a in assets)
    last = min(d.index[-1] for d in bars.values())
    age_h = (time.time() - last.timestamp()) / 3600.0
    if age_h < 3:
        print(g, "market looks open, left alone")
        continue
    bars = dict((a, d[d.index <= last]) for a, d in bars.items())
    lv = dict((a, livefeeds.load_live(a)) for a in assets)
    cfg = dict(CFG, assets=tuple(assets), birth=str((last - pd.Timedelta(days=live.LEARN_DAYS)).date()), voting=voting_for(g))
    if g in CFG.get("group_horizon", {}):
        cfg["horizon"] = CFG["group_horizon"][g]
    _s, common, rep = evcache.update(g, bars, dict((a, None) for a in assets), lv, cfg, log=lambda t: print(t, flush=True))
    print(g, "bars to", last, "rebuilt", rep["rebuilt"], "seconds", round(time.time() - t0), flush=True)
    del _s, bars
