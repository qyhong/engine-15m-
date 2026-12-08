# -*- coding: utf-8 -*-
"""H152's forward read (research/h152_read.py) on synthetic books. No network, no engine state.

    py -3 -m pytest -q -p no:cacheprovider tests/test_h152_read.py

Held here: only setups opened at or after the new book's first live bar count; a join is a LONG whose opening Lead is
at least the bar (OLD 3.0, CENTRED 3.0 and 3.73, BTC 5.0); no verdict before 30 closed OLD joins; the four lines of the
pass rule; the worst fall is h126.fall_r; the script only reads.
"""
import json
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))

import h152_read as h  # noqa: E402

T0 = 1_800_000_000_000
BAR = 900_000


def setup(k, r, lead, side=1, t0=T0):
    """The k-th setup after t0: opened k days in, closed half a day later."""
    t_in = t0 + k * 96 * BAR
    return {"t_in_ms": t_in, "t_out_ms": t_in + 48 * BAR, "side": side, "lead_pts": lead, "r": r, "why_in": "ENTER",
            "why_out": "STOP"}


def state(old_eth, cen_eth, old_btc=(), cen_btc=(), open_old=None):
    mind = lambda rows, o=None: {"mind": {"last_ms": T0, "setups": list(rows), "open": o}}   # noqa: E731
    return {"books": {h.OLD: {h.ETH: mind(old_eth, open_old), h.BTC: mind(old_btc)},
                      h.CENTRED: {h.ETH: mind(cen_eth), h.BTC: mind(cen_btc)}},
            "late_starts": {h.OLD: {h.ETH: {"ms": T0}, h.BTC: {"ms": T0}},
                            h.CENTRED: {h.ETH: {"ms": T0 - 500 * BAR}, h.BTC: {"ms": T0 - 500 * BAR}}}}


def test_the_registered_numbers_and_the_fall_convention():
    import h126_bounce_add as h126
    assert (h.OLD, h.CENTRED) == ("m_old_lead_trail", "m_centred_trail")
    assert (h.BAR_OLD, h.BAR_CENTRED, h.BAR_CONTROL, h.BAR_BTC, h.NEED) == (3.0, 3.0, 3.73, 5.0, 30)
    assert (h.MARGIN_R, h.FALL_SLACK_R, h.LAST_DAY) == (3.0, 3.0, date(2027, 6, 8))
    t, r = [3, 1, 2, 4], [-2.0, 1.0, -1.0, 0.5]                  # exit order: +1, -1, -2, +0.5 -> the fall is -3
    assert h.fall_r(t, r) == h126.fall_r(t, r) == -3.0


def test_only_setups_from_the_first_live_bar_on_and_only_longs_at_the_bar_count():
    old = [setup(-1, 9.0, 8.0),                                  # opened before the new book's first bar: never
           setup(0, 1.0, 3.0),                                   # at the bar exactly: joined ("at least")
           setup(1, 5.0, 2.99),                                  # under the bar
           setup(2, 7.0, 6.0, side=-1),                          # a short
           setup(3, -0.5, 4.0),
           dict(setup(4, 2.0, None)),                            # no recorded Lead: never joined, counted apart
           dict(setup(5, None, 4.0))]                            # no R
    cen = [setup(-3, 4.0, 9.0), setup(0, 2.0, 3.5), setup(1, -1.0, 3.73), setup(2, 3.0, 3.72)]
    sst = state(old, cen, old_btc=[setup(0, 1.5, 5.0), setup(1, 4.0, 4.99)], cen_btc=[setup(0, -1.0, 7.0)],
                open_old={"t_in_ms": T0 + 900 * BAR, "side": 1, "lead_pts": 3.2})
    lines, res = h.read(sst, date(2027, 3, 8))
    c = res["cells"]
    assert (c["old"]["n"], round(c["old"]["sum_r"], 9)) == (2, 0.5)
    assert (c["old"]["no_lead"], c["old"]["no_r"], c["old"]["open"]) == (1, 1, 1)
    assert (c["centred"]["n"], round(c["centred"]["sum_r"], 9)) == (3, 4.0)       # 3.5, 3.73, 3.72 at bar 3.0
    assert (c["control"]["n"], round(c["control"]["sum_r"], 9)) == (1, -1.0)      # 3.73 only (3.5 and 3.72 are under it)
    assert (c["btc_old"]["n"], c["btc_old"]["sum_r"]) == (1, 1.5) and (c["btc_centred"]["n"], c["btc_centred"]["sum_r"]) == (1, -1.0)
    assert c["old"]["fall_r"] == -0.5 and c["centred"]["fall_r"] == -1.0
    assert res["verdict"] is None and res["holds"] is None and not res["graded"]
    assert lines[-1] == "no verdict: 2 of 30"
    text = "\n".join(lines)
    assert text.count("(not graded)") == 4 and "holds" not in text and "FAILS" not in text and "VERDICT" not in text
    assert "bar 3.73" in text and "bar 5.00" in text and "1 with no recorded Lead" in text


def test_no_book_yet_and_the_last_day():
    lines, res = h.read({"books": {}, "late_starts": {}}, date(2026, 12, 9))
    assert lines[-1] == "no verdict: 0 of 30" and "no ETH book yet" in "\n".join(lines)
    sst = state([setup(k, 1.0, 4.0) for k in range(29)], [])
    assert h.read(sst, date(2027, 6, 7))[0][-1] == "no verdict: 29 of 30"
    lines, res = h.read(sst, date(2027, 6, 8))
    assert res["verdict"] == "too few to read" and lines[-1].startswith("too few to read: 29 of 30")
    assert "VERDICT" not in "\n".join(lines)


def graded(old_r, cen_r, ctl_r, old_first=0.0, cen_first=0.0):
    """30 closed OLD joins summing to old_r; CENTRED 3.0 summing to cen_r, of which ctl_r at 3.73 or above. The first
    setup of each book carries *_first (a fall when negative) and the second takes it back."""
    old = [setup(0, old_first, 4.0), setup(1, old_r - old_first, 4.0)] + [setup(k, 0.0, 4.0) for k in range(2, 30)]
    cen = [setup(0, cen_first, 3.2), setup(1, cen_r - ctl_r - cen_first, 3.2), setup(2, ctl_r, 5.0)]
    return state(old, cen)


def test_the_four_lines_and_the_verdicts():
    lines, res = h.read(graded(10.0, 6.0, 2.0), date(2027, 4, 1))
    assert res["graded"] and res["holds"] == [True, True, True, True] and res["verdict"] == "pass"
    assert any(x.startswith("VERDICT: PASS") for x in lines) and "\n".join(lines).count("holds") == 4
    assert not any(x.startswith("no verdict") for x in lines)
    _l, res = h.read(graded(9.0, 6.0, 2.0), date(2027, 4, 1))    # the margin is "at least 3.0R": exactly 3.0 holds
    assert res["holds"][0] is True
    _l, res = h.read(graded(8.99, 6.0, 2.0), date(2027, 4, 1))
    assert res["holds"] == [False, True, True, True] and res["verdict"] == "not shown"
    lines, res = h.read(graded(10.0, 6.0, 10.0), date(2027, 4, 1))               # the control did as well: pickier filter
    assert res["holds"] == [True, False, True, True] and res["verdict"] == "pickier filter, not the old helper"
    assert any("pickier filter, not the old helper" in x and "bar change" in x for x in lines)
    _l, res = h.read(graded(-1.0, -5.0, -6.0), date(2027, 4, 1))                 # ahead, but not above zero
    assert res["holds"] == [True, True, False, True] and res["verdict"] == "not shown"
    _l, res = h.read(graded(10.0, 6.0, 2.0, old_first=-4.5, cen_first=-1.0), date(2027, 4, 1))
    assert res["cells"]["old"]["fall_r"] == -4.5 and res["cells"]["centred"]["fall_r"] == -1.0
    assert res["holds"] == [True, True, True, False] and res["verdict"] == "not shown"
    _l, res = h.read(graded(10.0, 6.0, 2.0, old_first=-4.0, cen_first=-1.0), date(2027, 4, 1))   # 3.0R deeper: allowed
    assert res["holds"][3] is True and res["verdict"] == "pass"
    _l, res = h.read(graded(10.0, 6.0, 2.0), date(2027, 7, 1))   # 30 reached: the last day changes nothing
    assert res["verdict"] == "pass"


def test_the_script_only_reads(tmp_path, capsys):
    p = tmp_path / "shadow_state.json"
    p.write_text(json.dumps(graded(10.0, 6.0, 2.0)), encoding="utf-8")
    before = (p.read_bytes(), os.stat(p).st_mtime_ns, sorted(os.listdir(tmp_path)))
    assert h.main([str(p), "--today", "2027-04-01"]) == 0
    out = capsys.readouterr().out
    assert "VERDICT: PASS" in out and "The pass rule" in out
    assert (p.read_bytes(), os.stat(p).st_mtime_ns, sorted(os.listdir(tmp_path))) == before
    src = open(h.__file__, encoding="utf-8").read()
    assert '"w"' not in src and "json.dump" not in src and "os.replace" not in src and "os.remove" not in src


def test_it_reads_what_the_minds_write(tmp_path):
    """End to end on the engine's own record: both paper minds on a planted prep, then the read of their state."""
    from engine15 import centred_mind as cm, old_lead_mind as ol
    from test_old_lead_mind import live_now
    from test_regime_trust import ASSETS, fresh, planted
    prep = live_now(planted(n=700, birth=100), tmp_path)
    sst = fresh()
    cm.advance(prep, "crypto", ASSETS, 300, 400, sst)            # the centred book is older than the new one
    for stop in (550, 700):
        cm.advance(prep, "crypto", ASSETS, 300, stop, sst)
        ol.advance(prep, "crypto", ASSETS, 400, stop, sst)
    sst = json.loads(json.dumps(sst, default=float))             # as saved and loaded
    t0 = h.first_bar(sst, "ETHUSDT")
    assert t0 == sst["late_starts"][ol.NAME]["ETHUSDT"]["ms"] > sst["late_starts"][cm.NAME]["ETHUSDT"]["ms"]
    for book, key in ((ol.NAME, "old"), (cm.NAME, "centred")):
        rows = sst["books"][book]["ETHUSDT"]["mind"]["setups"]
        want = [s for s in rows if s["side"] == 1 and s["t_in_ms"] >= t0 and s["lead_pts"] is not None
                and s["lead_pts"] >= -100.0]
        got = h.joined_longs(sst, book, "ETHUSDT", -100.0, t0)   # every long from the first bar on
        assert got["n"] == len(want) and abs(got["sum_r"] - sum(s["r"] for s in want)) < 1e-9, key
    lines, res = h.read(sst, date(2026, 12, 9))
    assert lines[-1].startswith("no verdict: %d of 30" % res["cells"]["old"]["n"])
