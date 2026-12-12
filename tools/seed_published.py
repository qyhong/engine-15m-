# -*- coding: utf-8 -*-
"""Once, at the first deploy of report_card.py: fill out/live/published_<group>.csv with the odds the journal published.
   python seed_published.py <slim.jsonl.gz> <out dir>     (slim = research/out/weekly_miss_20261212/slim.jsonl.gz)
A file that exists is added to; a close it already holds is kept."""
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine15 import report_card as rc                                                    # noqa: E402
from engine15.config import CFG                                                           # noqa: E402


def main(slim, out):
    by = {}
    with gzip.open(slim, "rt", encoding="utf-8") as fh:
        for line in fh:
            e = json.loads(line)
            by.setdefault(e["a"], []).append({"asset": e["a"], "time": e["t"], "odds": {"up": e["o"][0], "down": e["o"][1]}})
    for g, assets in CFG["universes"]:
        rows = rc.note_published(rc.published_path(out, g), [e for a in assets for e in by.get(a, [])])
        print(g, len(rows), "published closes")


if __name__ == "__main__":
    main(*sys.argv[1:3])
