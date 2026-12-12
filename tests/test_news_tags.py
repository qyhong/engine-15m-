# -*- coding: utf-8 -*-
"""livefeeds.news reads both shapes of the feed's rows: "coins" (until 16 Nov 2026) and "assets" + "group" (since).
A headline that names the coin counts fully, a crypto headline that names none counts half, any other not at all."""
import json

import pytest

from engine15 import livefeeds

NOW = 1_800_000_000


def weights(tmp_path, asset, rows):
    items = [dict(r, t=NOW, title="t%d" % i, source="s", url="u") for i, r in enumerate(rows)]
    (tmp_path / "news.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    _reads, kept = livefeeds.news(asset, now_s=NOW, path=str(tmp_path))
    return dict((k["title"], k["weight"]) for k in kept)


@pytest.mark.parametrize("asset,want", [("BTCUSDT", {"t0": 1.0, "t2": 0.5, "t3": 1.0}),
                                        ("ETHUSDT", {"t1": 1.0, "t2": 0.5})])
def test_rows_with_assets_and_group(tmp_path, asset, want):
    assert weights(tmp_path, asset, [
        {"assets": ["BTCUSDT"], "group": "Crypto"}, {"assets": ["ETHUSDT"], "group": "Crypto"},
        {"assets": [], "group": "Crypto"}, {"assets": ["BTCUSDT", "SPX"], "group": "Markets"},
        {"assets": ["WTI", "BRENT"], "group": "Markets"}, {"assets": [], "group": "Markets"}]) == want


def test_the_old_rows_with_coins_count_as_before(tmp_path):
    rows = [{"coins": ["BTC"]}, {"coins": ["ETH"]}, {"coins": []}]
    assert weights(tmp_path, "BTCUSDT", rows) == {"t0": 1.0, "t2": 0.5}
