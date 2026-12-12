"""The members' paper copy of the Setups book and its alarm (engine15/members_view.py; plan M1 + M10, 8 Dec 2026)."""
from engine15 import members_view as mv

BANDS = {"window": 3, "sum_r_p05": -2.0, "sum_r_p10": -1.0, "won_pct_p05": 30.0, "won_pct_p10": 40.0}


def feed(sym, side, op, lead, by):
    return {"pos": {sym: {"side": side, "opened_utc": op, "lead_pts": lead, "opened_by": by, "eligible": True}}}


def closed(*rows):
    return {"closed_setups": [{"symbol": s, "side": sd, "opened_utc": op, "closed_utc": cl, "r": r, "why_out": w}
                              for s, sd, op, cl, r, w in rows]}


def run(steps, now="2026-12-08T00:00:00Z"):
    st, cards = None, []
    for setups, fd in steps:
        st, c = mv.update(st, setups, fd, BANDS, now_utc=now)
        if c:
            cards.append(c)
    return st, cards


def test_the_rule_longs_strictly_above_the_bar():
    assert mv.decide("BTCUSDT", "LONG", "2026-12-08T01:00:00Z", 5.1, "ENTER", None) == (True, "joined")
    assert mv.decide("BTCUSDT", "LONG", "2026-12-08T01:00:00Z", 5.0, "ENTER", None)[0] is False      # strictly above
    assert mv.decide("ETHUSDT", "LONG", "2026-12-08T01:00:00Z", 3.01, "FORCED", None)[0] is True
    assert mv.decide("ETHUSDT", "SHORT", "2026-12-08T01:00:00Z", -9.0, "ENTER", None)[0] is False    # longs only
    assert mv.decide("BTCUSDT", "LONG", "2026-12-08T01:00:00Z", None, "ENTER", None) == (False, "Lead unknown")


def test_forced_after_a_losing_first_stop_is_skipped_once():
    stop = {"joined": True, "why_out": "STOP", "r": -1.0, "closed_utc": "2026-12-08T00:00:00Z"}
    op = "2026-12-08T02:00:00Z"
    assert mv.decide("BTCUSDT", "LONG", op, 6.0, "FORCED", stop) == (False, "FORCED after a losing first stop")
    assert mv.decide("BTCUSDT", "LONG", op, 6.0, "ENTER", stop)[0] is True                  # only FORCED is skipped
    assert mv.decide("BTCUSDT", "LONG", op, 6.0, "FORCED", dict(stop, why_out="TRAIL_STOP"))[0] is True   # moved stop
    assert mv.decide("BTCUSDT", "LONG", op, 6.0, "FORCED", dict(stop, r=0.4))[0] is True    # not a losing stop
    assert mv.decide("BTCUSDT", "LONG", op, 6.0, "FORCED", dict(stop, joined=False))[0] is True   # members were not in
    old = dict(stop, closed_utc="2026-12-06T23:00:00Z")                                      # more than 24 h before
    assert mv.decide("BTCUSDT", "LONG", op, 6.0, "FORCED", old)[0] is True


def test_a_setup_is_settled_from_what_the_vault_was_told():
    op, cl = "2026-12-08T01:00:00Z", "2026-12-08T05:00:00Z"
    st, _ = run([({"closed_setups": []}, feed("BTCUSDT", "LONG", op, 7.5, "ENTER")),
                 (closed(("BTCUSDT", "LONG", op, cl, 1.4, "TRAIL_STOP")), {"pos": {}})])
    (s,) = st["settled"]
    assert s["joined"] and s["lead"] == 7.5 and s["by"] == "ENTER" and s["r"] == 1.4 and st["seen"] == {}


def test_a_setup_closed_before_the_watch_began_is_left_out_and_never_seen_counts_as_unknown():
    old = closed(("BTCUSDT", "LONG", "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z", 2.0, "TRAIL_STOP"))
    st, _ = run([(old, {})])
    assert st["settled"] == []
    new = closed(("ETHUSDT", "LONG", "2026-12-08T03:00:00Z", "2026-12-08T03:30:00Z", -1.0, "STOP"))
    st, _ = mv.update(st, new, {}, BANDS)
    assert st["settled"][0]["why"] == "Lead unknown" and not st["settled"][0]["joined"]


def test_the_alarm_speaks_once_low_and_once_back():
    steps, rows = [], []
    t = ["2026-12-08T%02d:00:00Z" % h for h in range(1, 24)]
    for i, r in enumerate([-1.0, -1.0, -1.0, 2.0, 2.0, 2.0]):
        op, cl = t[2 * i], t[2 * i + 1]
        steps.append(({"closed_setups": list(rows)}, feed("BTCUSDT", "LONG", op, 8.0, "ENTER")))
        rows.append({"symbol": "BTCUSDT", "side": "LONG", "opened_utc": op, "closed_utc": cl, "r": r, "why_out": "TRAIL_STOP"})
        steps.append(({"closed_setups": list(rows)}, {"pos": {}}))
    st, cards = run(steps)
    assert len(cards) == 2 and "below their history" in cards[0] and "back inside" in cards[1]
    assert st["low"] is False


def test_bands_file_loads():
    b = mv.load_bands()
    assert b and b["window"] == 20 and b["sum_r_p05"] < b["sum_r_p10"] < b["sum_r_median"]


def test_night_cards_wait_until_seven_sgt():
    from datetime import datetime, timezone
    from engine15 import telegram_notify as tn
    st, ev = {}, []
    night = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)          # 23:00 SGT
    tn.hold_or_send(st, ev, "card A", night)
    tn.release_held(st, ev, night)
    assert ev == [] and st["night_held"] == ["card A"]
    assert tn.is_night(datetime(2026, 12, 8, 22, 59, tzinfo=timezone.utc))      # 06:59 SGT
    day = datetime(2026, 12, 8, 23, 0, tzinfo=timezone.utc)            # 07:00 SGT
    tn.release_held(st, ev, day)
    tn.hold_or_send(st, ev, "card B", day)
    assert ev == ["card A", "card B"] and st["night_held"] == []


def _fall_run(rs, st=None):
    """Settle one joined BTC long per R in `rs` (one check each) and collect the fall-from-best cards."""
    st = st if st is not None else {}
    rows = st.pop("_rows", [])
    cards = []
    for r in rs:
        i = len(rows)
        op = "2026-12-%02dT%02d:00:00Z" % (10 + i // 12, (2 * i) % 24)
        cl = "2026-12-%02dT%02d:30:00Z" % (10 + i // 12, (2 * i) % 24)
        st, _ = mv.update(st, {"closed_setups": list(rows)}, feed("BTCUSDT", "LONG", op, 8.0, "ENTER"), None,
                          now_utc="2026-12-08T00:00:00Z")
        rows.append({"symbol": "BTCUSDT", "side": "LONG", "opened_utc": op, "closed_utc": cl, "r": r,
                     "why_out": "TRAIL_STOP"})
        st, _ = mv.update(st, {"closed_setups": list(rows)}, {"pos": {}}, None)
        c = mv.drawdown_update(st)
        if c:
            cards.append(c)
    st["_rows"] = rows
    return st, cards


def test_fall_warns_at_15r_then_trips_at_20r_each_once():
    st, cards = _fall_run([3.0] + [-1.0] * 14)          # best +3, now -11: 14R down
    assert cards == [] and st["dd"]["level"] == 0 and st["dd"]["peak"] == 3.0
    st, cards = _fall_run([-1.0], st)                    # 15R down
    assert len(cards) == 1 and "15R below its best" in cards[0] and "paper copy" in cards[0]
    assert "not their real results" in cards[0]
    st, cards = _fall_run([-1.0] * 5 + [1.0, -1.0], st)  # 20R, back to 19R, 20R again
    assert len(cards) == 1 and "20R breaker would trip now" in cards[0] and st["dd"]["level"] == 20.0
    st, cards = _fall_run([-2.0, 3.0, -3.0], st)        # deeper, bouncing, never back under 10R: no repeat
    assert cards == []
    assert st["dd"]["n"] == 26 and set(st["dd"]) == {"cum", "peak", "n", "level", "worst"}
    assert st["dd"]["worst"] == 22.0                     # the deepest point, best +3 to -19


def test_the_worst_fall_is_kept_after_the_fall_is_won_back_and_by_a_state_without_it():
    st, _ = _fall_run([2.0, -5.0])
    st, _ = _fall_run([9.0], st)                         # a new best: nothing below it now
    assert st["dd"]["worst"] == 5.0 and st["dd"]["peak"] == st["dd"]["cum"] == 6.0
    st, _ = _fall_run([-3.0], st)
    assert st["dd"]["worst"] == 5.0
    old = {"settled": [], "dd": {"cum": 0.0, "peak": 0.0, "n": 0, "level": 0}}      # as the server holds it on 12 Dec 2026
    assert mv.drawdown_update(old) is None and old["dd"]["worst"] == 0.0


def test_fall_recovers_under_10r_and_can_warn_again():
    st, cards = _fall_run([-1.0] * 15)
    assert len(cards) == 1 and "15R" in cards[0]
    st, cards = _fall_run([2.0, 2.0], st)                # 11R down: not yet recovered
    assert cards == []
    st, cards = _fall_run([1.5], st)                     # 9.5R down
    assert len(cards) == 1 and "back within 10R" in cards[0] and st["dd"]["level"] == 0
    st, cards = _fall_run([-6.0], st)                    # 15.5R down again: a new crossing
    assert len(cards) == 1 and "15R below its best" in cards[0]


def test_fall_jump_past_both_sends_the_20r_card_only_and_skips_unjoined():
    st = {"settled": [
        {"symbol": "BTCUSDT", "opened_utc": "2026-12-08T01:00:00Z", "closed_utc": "2026-12-08T02:00:00Z", "r": -9.0,
         "joined": False},
        {"symbol": "ETHUSDT", "opened_utc": "2026-12-08T01:00:00Z", "closed_utc": "2026-12-08T03:00:00Z", "r": -12.0,
         "joined": True},
        {"symbol": "BTCUSDT", "opened_utc": "2026-12-08T00:00:00Z", "closed_utc": "2026-12-08T01:00:00Z", "r": -9.0,
         "joined": True}]}
    c = mv.drawdown_update(st)
    assert "20R breaker" in c and "15R below" not in c and st["dd"]["cum"] == -21.0 and st["dd"]["n"] == 2
    assert mv.drawdown_update(st) is None                # nothing new, nothing repeated
    assert mv.drawdown_update(None) is None


def test_fall_cards_are_held_at_night():
    from datetime import datetime, timezone
    from engine15 import telegram_notify as tn
    st, cards = _fall_run([-1.0] * 15)
    tst, ev = {}, []
    night = datetime(2026, 12, 8, 16, 0, tzinfo=timezone.utc)          # 00:00 SGT
    tn.hold_or_send(tst, ev, cards[0], night)
    assert ev == [] and tst["night_held"] == [cards[0]]
    tn.release_held(tst, ev, datetime(2026, 12, 8, 23, 5, tzinfo=timezone.utc))      # 07:05 SGT
    assert ev == [cards[0]]
