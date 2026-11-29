# -*- coding: utf-8 -*-
"""zh_live -- after each live step, the Chinese maps for Mind 15's published files (engine15/zh.py does the work).

Owner, 28-29 Nov 2026: the website's other languages fully translated, from a fixed phrase book ("Don't use a key").

The step starts this module as its own process at the very end (live.start_zh) and does not wait for it, so it never
slows or stops a step, the vault feed or the push. It needs only engine15/zh_phrases.json: no key, no network.

For each of out/live/page.json, setups.json, stocks.json, b_trail_book.json and landing.json it writes X.zh.json
beside it and copies each map into MIND15_SETUPS_WEB_DIR (as setups.py does; page.zh.json is served from there by an SG
nested alias, never pushed). Patterns the book lacks go to out/live/zh_missing.json (counts over the runs), so the book
can be topped up. One run at a time (a lock file); one line per run in out/live/zh.log.

    py -3 -m engine15.zh_live          one run now
"""
import datetime as _dt
import json
import os
import shutil
import sys
import time

from . import zh
from .config import DATA_DIR, OUT_DIR

LIVE = os.path.join(OUT_DIR, "live")
DATA = DATA_DIR
MISSING = os.path.join(LIVE, "zh_missing.json")
MISSING_MAX = 500
LOCK = os.path.join(DATA, "zh.lock")
LOG = os.path.join(LIVE, "zh.log")
FILES = ("page.json", "setups.json", "stocks.json", "b_trail_book.json", "landing.json")
WEB_ENV = "MIND15_SETUPS_WEB_DIR"
STALE_LOCK_S = 3600


def ready():
    """True when there is a phrase book (the step starts a run only then)."""
    return os.path.isfile(zh.PHRASES)


def _lock():
    """True when this run holds the lock (a lock older than an hour is a crashed run's and is taken over)."""
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except FileExistsError:
        try:
            if time.time() - os.path.getmtime(LOCK) > STALE_LOCK_S:
                os.remove(LOCK)
                return _lock()
        except OSError:
            pass
        return False


def _say(line):
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (stamp, line))
        if os.path.getsize(LOG) > 2_000_000:                       # keep the log small: the last half stays
            with open(LOG, encoding="utf-8") as f:
                tail = f.readlines()[-2000:]
            with open(LOG, "w", encoding="utf-8") as f:
                f.writelines(tail)
    except OSError:
        pass


def _note_missing(missing):
    """Count the patterns the book lacks, most seen first (a small file to top the book up from)."""
    try:
        with open(MISSING, encoding="utf-8") as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    for p in missing:
        seen[p] = int(seen.get(p, 0)) + 1
    top = dict(sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))[:MISSING_MAX])
    zh.write_json(MISSING, top)


def run():
    """One pass over FILES. -> {name: (translated, total)}"""
    t = zh.load_phrases()
    if not t:
        return {}
    done, missing = {}, set()
    for name in FILES:
        src = os.path.join(LIVE, name)
        if not os.path.isfile(src):
            continue
        r = zh.run_file(src, t=t)
        if r is None:
            continue
        done[name] = r[:2]
        missing.update(r[2])
        out = zh.zh_path(src)
        web_dir = (os.environ.get(WEB_ENV) or "").strip()
        if web_dir:
            try:
                tmp = os.path.join(web_dir, "." + os.path.basename(out) + ".tmp")
                shutil.copyfile(out, tmp)
                os.chmod(tmp, 0o644)
                os.replace(tmp, os.path.join(web_dir, os.path.basename(out)))
            except OSError as e:
                _say("web copy of %s not written (%r)" % (os.path.basename(out), e))
    _note_missing(missing)
    return done


def main(argv=None):
    if not ready() or not _lock():
        return 0
    t0 = time.time()
    try:
        done = run()
        _say("; ".join("%s %d/%d" % (n, a, b) for n, (a, b) in done.items()) + " (%.0fs)" % (time.time() - t0))
    except Exception as e:                                         # never loud: the next step tries again
        _say("run failed (%r)" % (e,))
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
