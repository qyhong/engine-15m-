# -*- coding: utf-8 -*-
"""vault_feed's gold and silver path (owner, 3 Dec 2026; SEND_METALS, OFF until the vault's shadow package is installed):
the vault's symbols XAUUSDT / XAGUSDT, futures only, the trail voice only, and the opening Lead taken at the close that
decided the setup (a metal fills one bar late). BTC and ETH are untouched. No network.

    py -3 -m pytest tests/test_vault_metals.py -q
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine15 import vault_feed as vf  # noqa: E402
from test_vault_trail import bar, ep, trade_file, trail  # noqa: E402

DECIDED = bar(0)                 # the metal's deciding close (09:00)
OPENED = bar(1)                  # its fill: opened_utc = the deciding close + one bar (CFG fill_delay 1)


def gold(side="SHORT", **kw):
    kw.setdefault("entry", 3700.0)
    kw.setdefault("stop", 3780.0)
    kw.setdefault("price", 3695.0)
    m = trail("XAUUSD", side=side, opened=kw.pop("opened", OPENED), **kw)
    m["group"] = "metals"
    return m


def page_at(at, edge):
    return {"assets": {"XAUUSD": {"time": at.replace("T", " ")[:16], "edge_pts": edge}}}


@pytest.fixture
def metals(monkeypatch):
    monkeypatch.setattr(vf, "SEND_TRAIL", True)
    monkeypatch.setattr(vf, "SEND_METALS", True)


def test_the_metals_switch_is_off_in_the_shipped_code_and_off_means_btc_and_eth_only():
    from shipped_values import _literal
    assert _literal("engine15/vault_feed.py", "SEND_METALS") is False
    assert vf.symbols_on() == list(vf.ALLOWED)
    assert vf.symbols_on(["BTCUSDT"]) == ["BTCUSDT"]
    body = {"intent_id": "XAUUSDT.20261126T091500Z.close.futures", "market": "futures", "symbol": "XAUUSDT",
            "action": "close", "reference_price": "3700"}
    assert not vf.intent_ok(body)                                    # off: a metal exit is never sent


def test_the_vault_symbols_and_the_fill_delay():
    assert vf.vsym("XAUUSD") == "XAUUSDT" and vf.vsym("XAGUSD") == "XAGUSDT" and vf.vsym("BTCUSDT") == "BTCUSDT"
    assert vf.fill_delay("XAUUSD") == 1 and vf.fill_delay("XAGUSD") == 1 and vf.fill_delay("BTCUSDT") == 0
    assert vf._markets("LONG", "XAUUSDT") == ("futures",)            # no spot leg for a metal, even LONG
    assert vf._markets("LONG", "BTCUSDT") == ("spot", "futures")


def test_the_opening_lead_is_the_deciding_close_not_the_bar_after(metals, tmp_path):
    st, d = {}, str(tmp_path)
    vf.track("XAUUSD", gold(side="FLAT", at=DECIDED), st, d, 1, page=page_at(DECIDED, -6.4))   # decides, still FLAT
    vf.track("XAUUSD", gold(side="FLAT", at=OPENED), st, d, 2, page=page_at(OPENED, -2.1))     # fills (not shown yet)
    vf.track("XAUUSD", gold(at=bar(2), edge=1.0), st, d, 3, page=page_at(bar(2), -1.0))         # first sight
    assert st["pos"]["XAUUSD"]["lead_pts"] == -6.4                   # 09:00's reading, not 09:15's -2.1
    assert [h["bar"] for h in st["lead_hist"]["XAUUSD"]] == [DECIDED, OPENED, bar(2)]
    vf.track("XAUUSD", gold(at=bar(3), edge=9.0), st, d, 4, page=page_at(bar(3), -9.0))
    assert st["pos"]["XAUUSD"]["lead_pts"] == -6.4                   # fixed for the setup's life
    assert len(st["lead_hist"]["XAUUSD"]) <= vf.LEAD_HIST


def test_no_reading_at_the_deciding_close_means_no_lead(metals, tmp_path):
    st, d = {}, str(tmp_path)
    vf.track("XAUUSD", gold(side="FLAT", at=OPENED), st, d, 1, page=page_at(OPENED, -2.1))
    vf.track("XAUUSD", gold(at=bar(2)), st, d, 2, page=page_at(bar(2), -1.0))
    assert "lead_pts" not in st["pos"]["XAUUSD"]                     # the vault reads a missing Lead as "does not pass"


def test_a_page_reading_of_another_bar_is_not_used():
    assert vf.page_lead(page_at(bar(1), -5.0), "XAUUSD", bar(1)) == -5.0
    assert vf.page_lead(page_at(bar(1), -5.0), "XAUUSD", bar(2)) is None
    assert vf.page_lead(None, "XAUUSD", bar(1)) is None


def test_a_metal_setup_closes_on_futures_only_under_the_vault_symbol(metals, tmp_path):
    st, d = {}, str(tmp_path)
    vf.track("XAUUSD", gold(side="FLAT", at=DECIDED), st, d, 1, page=page_at(DECIDED, -6.4))
    vf.track("XAUUSD", gold(at=bar(2)), st, d, 2, page=page_at(bar(2), -1.0))
    vf.track("XAUUSD", gold(stop=3690.0, price=3650.0, active=True, window=False, at=bar(5)), st, d, 3)
    (iid, it), = st["intents"].items()
    assert iid.startswith("XAUUSDT.20261126T091500Z.ms.") and it["body"]["symbol"] == "XAUUSDT"
    assert it["body"]["market"] == "futures" and vf.intent_ok(it["body"])
    it["status"] = "sent"
    trade_file(tmp_path, "b_trail_setups", "XAUUSD", OPENED, "SHORT", "3690.0", "TRAIL")
    vf.track("XAUUSD", gold(side="FLAT", price=3692.0, at=bar(6)), st, d, 4)
    closes = sorted(k for k in st["intents"] if ".close." in k)
    assert closes == ["XAUUSDT.20261126T091500Z.close.futures"]
    assert st["intents"][closes[0]]["body"]["reference_price"] == "3690"


def test_the_book_goes_out_as_xauusdt_with_the_opening_lead(metals, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(vf, "load_config", lambda p: ({"port": 1, "secret_file": "s", "ca": "a", "cert": "c", "key": "k"},
                                                      None))
    monkeypatch.setattr(vf, "read_secret", lambda p: b"x" * 32)
    monkeypatch.setattr(vf, "client_tls", lambda ca, cert, key: (object(), None))
    monkeypatch.setattr(vf, "post", lambda port, s, t, op, body, timeout=None: calls.append((op, body)) or (200, {"ok": True}))

    def run(markets, at, edge, now):
        (tmp_path / "setups.json").write_text(json.dumps({"markets": markets}), encoding="utf-8")
        (tmp_path / "page.json").write_text(json.dumps(page_at(at, edge)), encoding="utf-8")
        lines = []
        vf.run(str(tmp_path / "setups.json"), log=lines.append, environ={vf.CONFIG_ENV: "x", vf.SYMBOLS_ENV: "BTCUSDT"},
               state_path=str(tmp_path / "state.json"), trades_dir=str(tmp_path), now=now)
        return lines

    run([gold(side="FLAT", at=DECIDED)], DECIDED, -6.4, ep(DECIDED) + 300)
    run([gold(side="FLAT", at=OPENED)], OPENED, -2.1, ep(OPENED) + 300)
    calls.clear()
    run([gold(at=bar(2))], bar(2), -1.0, ep(bar(2)) + 300)
    (op, body), = calls
    assert op == "submit_book" and body["book"]["symbol"] == "XAUUSDT" and body["book"]["lead_pts"] == -6.4
    assert body["book"]["opened_utc"] == OPENED and body["book"]["exit_rule"] == "trail"


def test_a_metal_off_the_trail_voice_is_not_sent(metals, tmp_path, monkeypatch):
    monkeypatch.setattr(vf, "load_config", lambda p: (None, "no config"))
    m = gold(at=bar(2))
    m["exit_rule"] = None                                            # the targets voice
    (tmp_path / "setups.json").write_text(json.dumps({"markets": [m]}), encoding="utf-8")
    lines = []
    vf.run(str(tmp_path / "setups.json"), log=lines.append, environ={vf.CONFIG_ENV: "x", vf.SYMBOLS_ENV: "BTCUSDT"},
           state_path=str(tmp_path / "state.json"), trades_dir=str(tmp_path), now=ep(bar(2)) + 300)
    assert "vault: XAUUSD not sent (not on the trail voice)" in lines
