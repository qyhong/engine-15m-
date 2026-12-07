# -*- coding: utf-8 -*-
"""The slow-run warning (telegram_notify.slow_update): one card when a run is not done 10 min after its close, one when
its page lands; nothing on a normal run."""
from datetime import datetime, timezone

from engine15 import telegram_notify as tn


def at(hm):
    h, m = hm.split(":")
    return datetime(2026, 12, 8, int(h), int(m), tzinfo=timezone.utc)


def page(hm):
    return {"generated_utc": "2026-12-08T%s:00Z" % hm}


def test_normal_run_no_card():
    st, card = tn.slow_update({}, page("10:02"), at("10:12"))
    assert card is None and not st.get("warned")


def test_slow_run_one_card_then_finished():
    st, card = tn.slow_update({}, page("09:47"), at("10:09"))       # 9 min after the close: not yet
    assert card is None
    st, card = tn.slow_update(st, page("09:47"), at("10:10"))
    assert "Engine run slow" in card and "10:00 UTC" in card
    st, card = tn.slow_update(st, page("09:47"), at("10:13"))       # still slow: no second card
    assert card is None
    st, card = tn.slow_update(st, page("10:14"), at("10:15"))       # the 10:00 run's page lands
    assert "Engine run finished" in card and "14 min" in card and not st["warned"]
    st, card = tn.slow_update(st, page("10:14"), at("10:16"))
    assert card is None


def test_stuck_past_the_next_close_no_extra_card():
    st, _ = tn.slow_update({}, page("09:47"), at("10:10"))
    st, card = tn.slow_update(st, page("09:47"), at("10:26"))       # the 10:15 run is late too: "Engine quiet" covers it
    assert card is None and st["warned"] == "2026-12-08T10:00:00Z"


def test_bad_page_changes_nothing():
    assert tn.slow_update({"warned": None}, {}, at("10:20")) == ({"warned": None}, None)
    assert tn.slow_update({}, None, at("10:20")) == ({}, None)
