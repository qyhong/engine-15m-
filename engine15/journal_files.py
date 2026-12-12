# -*- coding: utf-8 -*-
"""journal_files -- the live journal's day files on disk: plain for the last days, gzip for the older ones.

A day of the journal (journal/<YYYY-MM-DD>.jsonl) is about 52 MB and nothing ever removed one, so the journal was what
filled the engine's disk (12 Dec 2026: 85% full). `pack` gzips each day older than `keep` days to <day>.jsonl.gz. It is
lossless: the copy is read back and its SHA-256 compared with the original before the original is removed. Readers go
through `day_files` and `open_day`, which take either form; if both exist, the plain file wins (it is the one written).

    /data/venv/bin/python -m engine15.journal_files pack [--keep 14] [--dir journal]     (mind15-journal-pack.timer, daily)

Standard library only, so every reader can import it.
"""
import gzip
import hashlib
import os
import re
import sys
import time

DAY = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl(\.gz)?$")
KEEP_DAYS = 14


def day_files(journal_dir, start=None, end=None):
    """[(day, path)] of the LIVE day files in [start, end] (inclusive), oldest first. Never journal/replay/."""
    got = {}
    try:
        names = sorted(os.listdir(journal_dir))                       # "x.jsonl" sorts before "x.jsonl.gz"
    except OSError:
        return []
    for n in names:
        m = DAY.match(n)
        if m and (start is None or m.group(1) >= start) and (end is None or m.group(1) <= end):
            got.setdefault(m.group(1), os.path.join(journal_dir, n))
    return sorted(got.items())


def day_file(journal_dir, day):
    """The path of one day's file, plain or packed, or None."""
    for ext in (".jsonl", ".jsonl.gz"):
        p = os.path.join(journal_dir, day + ext)
        if os.path.exists(p):
            return p
    return None


def open_day(path, mode="rt"):
    """Open a day file for reading, as text (utf-8) or bytes ("rb")."""
    kw = {} if "b" in mode else {"encoding": "utf-8"}
    return gzip.open(path, mode, **kw) if path.endswith(".gz") else open(path, mode, **kw)


def _sha(path, opener):
    h = hashlib.sha256()
    with opener(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pack(journal_dir, keep=KEEP_DAYS, today=None, log=print):
    """Gzip every plain day file more than `keep` days old. -> (files packed, bytes freed)."""
    today = today or time.strftime("%Y-%m-%d", time.gmtime())
    now = time.mktime(time.strptime(today, "%Y-%m-%d"))
    done = freed = 0
    for day, path in day_files(journal_dir):
        if path.endswith(".gz") or (now - time.mktime(time.strptime(day, "%Y-%m-%d"))) / 86400.0 <= keep + 0.5:
            continue
        out, tmp = path + ".gz", path + ".gz.tmp"
        before, stamp = os.path.getsize(path), os.stat(path).st_mtime
        with open(path, "rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
            for block in iter(lambda: src.read(1 << 20), b""):
                dst.write(block)
        if _sha(tmp, gzip.open) != _sha(path, open) or os.path.getsize(path) != before:
            os.remove(tmp)
            log("journal pack: %s NOT packed (the copy does not match)" % day)
            continue
        os.utime(tmp, (stamp, stamp))
        os.replace(tmp, out)
        os.remove(path)
        done, freed = done + 1, freed + before - os.path.getsize(out)
        log("journal pack: %s %.1f MB -> %.1f MB" % (day, before / 1e6, os.path.getsize(out) / 1e6))
    log("journal pack: %d day(s) packed, %.0f MB freed" % (done, freed / 1e6))
    return done, freed


def main(argv):
    if not argv or argv[0] != "pack":
        print(__doc__)
        return 2
    opt = dict(zip(argv[1::2], argv[2::2]))
    if "--dir" not in opt:
        from .config import JOURNAL_DIR
        opt["--dir"] = JOURNAL_DIR
    pack(opt["--dir"], int(opt.get("--keep", KEEP_DAYS)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
