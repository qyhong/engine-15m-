"""Line endings stay as they are (8 Dec 2026, post-mortem: three commits flipped a file's line endings and showed a
small change as a whole-file rewrite, once in the money-path engine15/backtest.py). tools/eol_lock.json records each
code file's style (crlf or lf, as git stores it; the laptop copies were made to match on 8 Dec); a file written back with the other style fails here, and so
the deploy, which runs every test. To change a file's style on purpose, change its entry in the lock in the same commit.
A file not in the lock (a new one) is not checked."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "tools", "eol_lock.json")


def style(path):
    with open(path, "rb") as fh:
        b = fh.read()
    crlf = b.count(b"\r\n")
    lf = b.count(b"\n") - crlf
    if crlf and lf:
        return "mixed"
    return "crlf" if crlf else "lf"


def test_no_file_changed_its_line_endings():
    with open(LOCK, encoding="utf-8") as fh:
        lock = json.load(fh)
    assert len(lock) > 300
    bad = []
    for rel, want in sorted(lock.items()):
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            continue                                   # removed files are not this test's business
        got = style(p)
        if got != want and not (want == "crlf" and got == "lf" and os.path.getsize(p) == 0):
            bad.append("%s: %s, recorded %s" % (rel, got, want))
    assert not bad, "line endings changed (write the file back in its recorded style):\n" + "\n".join(bad)
