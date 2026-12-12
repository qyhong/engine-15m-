# -*- coding: utf-8 -*-
"""report_card -- three honest readouts beside the scoreboard (owner, 12 Dec 2026: the ten tasks, 7 and 8, and the label
fault found in task 1). READ ONLY towards every book: no rule, reading, vote or size uses any of this.

sides(files)       every book's closed live trades split into LONG and SHORT, each side judged like a book (30 trades, the
                   same 90% range). Why: one total hid that the forward profit came almost only from shorts in one long fall.
real_bets(...)     how many INDEPENDENT bets the open Setups trades are worth. With n trades of equal weight, sides s and the
                   correlations c of the markets' daily moves, bets = n^2 / sum(s_i s_j c_ij), never above n: 1 when all
                   move as one, n when they are unrelated. Opposite sides that cancel count as n, not more.
as_published(...)  the hit rates of the odds AS PUBLISHED at each close. page.json's `learning` and `horizon_skill` grade the
                   odds the CURRENT mind gives for past days (the store is recomputed), so after a change of the mind they
                   no longer say how the published calls went. Kept in out/live/published_<group>.csv, 35 days; a close
                   already there is never overwritten.
"""
import csv
import glob
import json
import os
import time

import numpy as np

DAYS = 90                        # weekdays of daily moves for the correlations
MIN_DAYS = 40
CLOSE_H = 20                     # a day's price = the last 15-minute close at or before 20:00 UTC
KEEP_MS = 35 * 86400000
BAR_MS = 900000
SIDES_NOTE = "Closed live trades split by side. A side is judged once it has 30 trades, like a book."
BETS_NOTE = "Open Setups trades that move together count as one bet. From daily moves; a readout, no limit is enforced."
PUBLISHED_NOTE = "Graded on the odds as they were published at each close, not on what today's version would say."


# ------------------------------------------------------------------ longs and shorts apart
def _side(v):
    s = str(v).strip().upper()
    return 1 if s in ("1", "1.0", "+1", "LONG") else -1 if s in ("-1", "-1.0", "SHORT") else 0


def read_sides(paths):
    """{1: [pnl ...], -1: [...]} of trade files; a trade closed in parts counts once (reports.per_entry)."""
    from .reports import per_entry
    raw = {1: [], -1: []}
    for p in paths:
        try:
            with open(p, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    try:
                        v = float(r.get("pnl_usd") or "nan")
                    except ValueError:
                        continue
                    s, t = _side(r.get("side")), (r.get("time_in") or "").strip()
                    if s and v == v:
                        raw[s].append(((os.path.basename(p), t) if t else None, v))
        except OSError:
            continue
    return dict((s, per_entry(x)) for s, x in raw.items())


def sides(live_dir, playbook_rows=None):
    """{"note", "rows": [{"book", "long": stats, "short": stats}]}: the main books, the shadows, the strategy books."""
    from .reports import _stats
    files = {"main": glob.glob(os.path.join(live_dir, "trades_*.csv"))}
    for p in sorted(glob.glob(os.path.join(live_dir, "shadow_trades_*.csv"))):
        files.setdefault(("shadow", os.path.basename(p)[len("shadow_trades_"):].rsplit("_", 1)[0]), []).append(p)
    got = [("main", "main", read_sides(files.pop("main")))] + [(k[1], k[0], read_sides(v)) for k, v in sorted(files.items())]
    strat = {}
    for r in playbook_rows or []:
        if r.get("status") == "CLOSED" and r.get("pnl_usd") is not None and _side(r.get("side")):
            strat.setdefault(r.get("book"), {1: [], -1: []})[_side(r.get("side"))].append(float(r["pnl_usd"]))
    got += [(b, "strategy", v) for b, v in sorted(strat.items())]
    return {"note": SIDES_NOTE, "rows": [{"book": b, "kind": k, "long": _stats(v[1]), "short": _stats(v[-1])} for b, k, v in got]}


# ------------------------------------------------------------------ how many real bets
def daily_moves(times_ms, close, days=DAYS, hour=CLOSE_H):
    """{day number: log move since the weekday before}, from the last close at or before `hour` UTC each weekday."""
    t, c = np.asarray(times_ms, dtype="int64") + BAR_MS, np.asarray(close, float)
    ok = np.isfinite(c) & (c > 0)
    t, c = t[ok], c[ok]
    if not len(t):
        return {}
    last = int((t[-1] - hour * 3600000) // 86400000)
    out, prev = {}, None
    for d in range(last - int(days * 1.4) - 3, last + 1):
        if (d + 3) % 7 >= 5:                                          # day 0 was a Thursday: 5, 6 = Saturday, Sunday
            continue
        j = int(np.searchsorted(t, d * 86400000 + hour * 3600000, side="right")) - 1
        if j < 0 or d * 86400000 + hour * 3600000 - t[j] > 4 * 86400000:
            prev = None
            continue
        if prev is not None:
            out[d] = float(np.log(c[j] / prev))
        prev = c[j]
    return dict(sorted(out.items())[-days:])


def real_bets(trades, moves):
    """trades {market: +1 / -1}, moves {market: daily_moves} -> the readout, or None without an open trade."""
    names = sorted(a for a, s in trades.items() if s)
    if not names:
        return None
    n, C, few = len(names), np.eye(len(names)), []
    for i in range(n):
        for j in range(i):
            a, b = moves.get(names[i]) or {}, moves.get(names[j]) or {}
            both = sorted(set(a) & set(b))
            x, y = np.array([a[d] for d in both]), np.array([b[d] for d in both])
            if len(both) < MIN_DAYS or x.std() == 0 or y.std() == 0:
                few.append([names[j], names[i]])                      # unknown: treated as unrelated, and said
                continue
            C[i, j] = C[j, i] = float(np.corrcoef(x, y)[0, 1])
    s = np.array([trades[a] for a in names], float)
    tot = float(s @ C @ s)
    bets = n if tot <= n else n * n / tot
    pairs = sorted(([names[j], names[i], round(float(C[i, j]), 2), bool(s[i] == s[j])] for i in range(n) for j in range(i)),
                   key=lambda r: -abs(r[2]))
    return {"trades": n, "bets": round(float(bets), 1), "longs": int((s > 0).sum()), "shorts": int((s < 0).sum()),
            "days": DAYS, "closest_pairs": pairs[:4], "unknown_pairs": few, "note": BETS_NOTE,
            "pair_fields": "[market, market, correlation of daily moves, same side]"}


def open_setups(live_dir):
    """{market: +1 / -1} of setups.json's open trades."""
    with open(os.path.join(live_dir, "setups.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    return dict((m["symbol"], _side(m.get("side"))) for m in doc.get("markets") or [] if _side(m.get("side")))


def tail_closes(path, since_ms):
    """(open times ms, closes) of a 15m bar file from since_ms on; only the file's tail is read."""
    with open(path, "rb") as fh:
        head = fh.readline().decode("utf-8").strip().split(",")
        c = head.index("close")
        fh.seek(0, os.SEEK_END)
        size, back = fh.tell(), 1 << 20
        while True:
            fh.seek(max(0, size - back))
            rows = fh.read().split(b"\n")[1:]
            first = next((r for r in rows if r.strip()), None)
            if back >= size or first is None or int(float(first.split(b",", 1)[0])) <= since_ms:
                break
            back *= 2
    t, v = [], []
    for r in rows:
        p = r.split(b",")
        if len(p) > c and p[0].strip():
            try:
                ms, x = int(float(p[0])), float(p[c])
            except ValueError:
                continue
            if ms >= since_ms:
                t.append(ms)
                v.append(x)
    return t, v


def bets_block(live_dir, path_for=None):
    """real_bets on the live files. None when nothing is open."""
    if path_for is None:
        from .data import path_for
    trades = open_setups(live_dir)
    since = int((time.time() - (DAYS * 1.4 + 10) * 86400) * 1000)
    return real_bets(trades, dict((a, daily_moves(*tail_closes(path_for(a), since))) for a in trades))


# ------------------------------------------------------------------ the odds as published
def published_path(out_dir, group):
    return os.path.join(out_dir, "published_%s.csv" % group)


def _ms(t):
    import calendar
    return calendar.timegm(time.strptime(str(t)[:16], "%Y-%m-%d %H:%M")) * 1000


def read_published(path):
    """{(market, close ms): (up, down)}"""
    out = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for r in csv.reader(fh):
                if len(r) == 4 and r[1].isdigit():
                    out[(r[0], int(r[1]))] = (float(r[2]), float(r[3]))
    except (OSError, ValueError):
        pass
    return out


def note_published(path, entries):
    """Add this step's entries (a close already noted keeps its first odds), drop rows over 35 days old, -> the rows."""
    rows, new = read_published(path), False
    for e in entries or []:
        o = e.get("odds") or {}
        k = (e["asset"], _ms(e["time"]))
        if k not in rows and o.get("up") is not None and o.get("down") is not None:
            rows[k] = (float(o["up"]), float(o["down"]))
            new = True
    if new:
        cut = max(k[1] for k in rows) - KEEP_MS
        rows = dict((k, v) for k, v in rows.items() if k[1] >= cut)
        with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
            for (a, t), (u, d) in sorted(rows.items(), key=lambda x: (x[0][1], x[0][0])):
                fh.write("%s,%d,%.4f,%.4f\n" % (a, t, u, d))
        os.replace(path + ".tmp", path)
    return rows


def days_back(times, days):
    """The first session of the last `days` calendar days (the page's other windows count days * 96 stored sessions, which
    on a market that closes at night or at weekends reaches much further back: H173, 30 "days" of oil were 50)."""
    return int(times.searchsorted(times[-1] - np.timedelta64(int(days), "D"), side="right")) if len(times) else 0


def grade_published(store, rows, lo, hi):
    """Counts over sessions lo .. hi-1, as export._learning counts them, on the published odds."""
    from . import labels
    c = dict((k, 0) for k in ("right", "wrong", "neither", "edge_calls", "edge_right"))
    opens = [int(x.timestamp() * 1000) for x in store["times"][lo:hi]]
    for a in store["assets"]:
        for i, t in enumerate(opens):
            y, o = store["y"][a][lo + i], rows.get((a, t + BAR_MS))
            if o is None or not y >= 0:
                continue
            if y == 0:
                c["neither"] += 1
                continue
            e = o[0] - o[1]
            hit = (e > 0 and y == labels.UP) or (e < 0 and y == labels.DOWN)
            c["right" if hit else "wrong"] += 1
            if abs(e) >= 0.05 - 1e-9:
                c["edge_calls"] += 1
                c["edge_right"] += int(hit)
    return c
