# -*- coding: utf-8 -*-
"""H124: the paper shadow b_trail_tw is b_trail_setups plus H67's filter and H68's wait (run()'s own keys), reaches nothing
else, and leaves every other book as it was. (The money-path golden tests pin b_targets and b_trail_setups.)"""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine15 import setups, setups_voice, shadows, signals  # noqa: E402


def test_the_rule_is_the_trail_book_plus_the_two_tested_keys():
    tw, base = shadows.CHALLENGERS["b_trail_tw"], shadows.CHALLENGERS["b_trail_setups"]
    assert base["rule"] == {"trail": True, "early": True} and base["cfg"] == {}
    assert tw["rule"] == dict(base["rule"], trend_days=30, wait_after_stop=True) and tw["cfg"] == {}
    assert shadows.CHALLENGERS["b_trend30"]["rule"]["trend_days"] == 30
    assert shadows.CHALLENGERS["b_wait_stop"]["rule"]["wait_after_stop"] is True


def test_nothing_published_reads_it():
    assert "b_trail_tw" not in setups_voice.BOOKS.values() and setups.BOOK == "b_targets" and signals.BOOK == "b_targets"
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine15")
    for name in ("vault_feed.py", "setups.py", "setups_voice.py", "signals.py", "trail_preview.py"):
        with open(os.path.join(here, name), encoding="utf-8") as fh:
            assert "b_trail_tw" not in fh.read(), name
