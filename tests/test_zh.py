# -*- coding: utf-8 -*-
"""engine15.zh: the Chinese maps for the website's data files, from a fixed phrase book (owner, 29 Nov 2026: "Don't use a
key"). No model, no network."""
import io
import json
import os

from engine15 import zh

TW, CN = "zh-TW", "zh-CN"
BOOK = {
    "HOLD SHORT": {TW: "續抱做空", CN: "继续做空"},
    "the lead is still with the position ([[0]] pts)": {TW: "領先仍在持倉一方（[[0]] 點）", CN: "领先仍在持仓一方（[[0]] 点）"},
    "Biggest ask wall": {TW: "最大賣單牆", CN: "最大卖单墙"},
    "[[0]] move [[1]] sd": {TW: "[[0]] 波動 [[1]] 標準差", CN: "[[0]] 波动 [[1]] 标准差"},
    "Trend": {TW: "趨勢", CN: "趋势"},
    "[[0]] percentile": {TW: "第 [[0]] 百分位", CN: "第 [[0]] 百分位"},
    "[[0]] leads": {TW: "[[0]] 領先", CN: "[[0]] 领先"},
}
DOC = {"generated_utc": "2026-11-28T12:00:00Z",
       "assets": {"BTCUSDT": {"decision": "HOLD SHORT: the lead is still with the position (+6.7 pts).",
                              "sym": "BTCUSDT", "url": "https://example.com/a b", "name": "Some Name Here",
                              "facts": [["Trend", "Biggest ask wall; 1h move 0.4 sd · 4h move 1.2 sd"]],
                              "when": "2026-11-28 12:00", "code": "TRAIL_STOP", "id_like": "risk_to_all_stops_usd",
                              "raw": {"news": [{"title": "Bitcoin tops $61,000"}]}, "other": "Nobody translated this line yet"}}}


def test_collect_takes_prose_and_leaves_names_codes_dates_links_and_headlines():
    got = zh.collect(DOC)
    assert "HOLD SHORT: the lead is still with the position (+6.7 pts)." in got and "Trend" in got
    for no in ("BTCUSDT", "https://example.com/a b", "2026-11-28 12:00", "TRAIL_STOP", "Some Name Here",
               "risk_to_all_stops_usd", "Bitcoin tops $61,000"):
        assert no not in got, no


def test_names_are_never_collected():
    got = zh.collect({"books": [{"name": "BH ALPHA (paper)", "note": "flat since the stop"}], "tags": ["trend follow"]})
    assert got == {"flat since the stop"}


def test_old_model_name_becomes_the_brand_in_keys():
    assert zh.collect({"a": "Kro" + "nos forecast: up 3 of 5."}) == {"AlphaPrediction AI forecast: up 3 of 5."}


def test_mask_round_trips_numbers_and_tickers():
    for s in ("Downtrend (last swing high 62,126.09, low 58,469.93) -1.4% $108k 15m 2x 1R",
              "BTC at 60,298, ETH at 2,001.5 from the 16:45 bar", "a price of 62, then 63"):
        pat, vals = zh.mask(s)
        assert zh.unmask(pat, vals) == s
    assert zh.mask("a price of 62, then 63")[0] == "a price of [[0]], then [[1]]"          # the comma is not the number's
    assert zh.mask("BTC leads by 6.7 pts")[0] == zh.mask("ETH leads by 12 pts")[0] == "[[0]] leads by [[1]] pts"


def test_translate_whole_pieces_then_comma_parts_and_chinese_marks():
    assert zh.translate("HOLD SHORT: the lead is still with the position (+6.7 pts).", BOOK, TW) == \
        "續抱做空：領先仍在持倉一方（+6.7 點）。"
    assert zh.translate("Biggest ask wall; 1h move 0.4 sd · 4h move 1.2 sd", BOOK, CN) == \
        "最大卖单墙；1h 波动 0.4 标准差 · 4h 波动 1.2 标准差"
    assert zh.translate("87th percentile", BOOK, TW) == "第 87 百分位"                        # an ordinal loses its ending
    assert zh.translate("Trend, Nobody knows this", BOOK, TW) is None                       # never half a sentence
    assert zh.translate("ETH leads", BOOK, TW) == "ETH 領先"
    assert zh.translate("ETH leads. Biggest ask wall.", BOOK, TW) == "ETH 領先。最大賣單牆。"      # the stop between sentences
    assert zh.translate("1.5 percentile. 87th percentile", BOOK, CN) == "第 1.5 百分位。第 87 百分位"


def test_level_names_combine_freely():
    t = zh.load_phrases()
    s = "ETH at 1,650 is testing support at 1,650 (round number + pivot zone). Will it hold (long) or break (short)?"
    z = zh.translate(s, t, TW)
    assert z is not None and "整數關卡 + 樞軸區）" in z and "ETH" in z and "1,650" in z
    assert zh.translate("ETH at 1,650 is testing support at 1,650 (a name nobody knows)", t, TW) is None


def test_stacked_levels_and_model_names():
    t = zh.load_phrases()
    z = zh.translate("it sits with the 4h SMA 50 (59,484) and the prior-week high (59,500) (2 levels stacked within 0.25 ATR)", t, TW)
    assert z == "與 4h SMA 50（59,484）重疊 / 前週高點（59,500）（0.25 ATR 內堆疊 2 個價位）", z
    assert zh.mask("-1.0 (model m5_20261130T000802Z")[0] == "[[0]] (model [[1]]"
    assert zh.translate("this and that (a name)", t, TW) is None             # "and" is cut only in a list of levels


def test_dates_and_weekdays_are_values_written_the_chinese_way():
    assert zh.mask("prices of 26 Nov 2026")[0] == zh.mask("prices of 1 Dec 2026")[0] == "prices of [[0]]"
    for v, tw in (("26 Nov 2026", "2026 年 11 月 26 日"), ("Wed 09 Dec", "12 月 9 日週三"), ("Oct 2020", "2020 年 10 月"),
                  ("Friday", "週五"), ("Nov 06", "11 月 6 日"), ("-1.4%", "-1.4%"), ("87th", "87"), ("BTC", "BTC")):
        assert zh.value(v, TW) == tw
    assert zh.value("Friday", CN) == "周五" and zh.value("Friday") == "Friday"
    pat, vals = zh.mask("AVGO Wed 09 Dec after the close, May 2027, 16:45")
    assert zh.unmask(pat, vals) == "AVGO Wed 09 Dec after the close, May 2027, 16:45"
    assert zh.translate("Wed 09 Dec", BOOK, TW) == "12 月 9 日週三"


def test_run_file_writes_the_map_and_names_what_is_missing(tmp_path):
    src = tmp_path / "page.json"
    src.write_text(json.dumps(DOC), encoding="utf-8")
    done, total, missing = zh.run_file(str(src), t=BOOK)
    m = json.loads((tmp_path / "page.zh.json").read_text(encoding="utf-8"))
    assert m["schema"] == 1 and m["translated"] == done == total - 1
    assert missing == ["Nobody translated this line yet"]
    assert "Nobody translated this line yet" not in m[TW]
    assert set(m[TW]) == set(m[CN])
    assert json.loads(src.read_text(encoding="utf-8")) == DOC                                # the data file is untouched


def test_good_rules():
    assert not zh.good("lead", "") and not zh.good("lead", "still English") and not zh.good("x", "Kro" + "nos 說")
    assert not zh.good("edge", "優勢") and not zh.good("edge", "优势")
    assert not zh.good("lead of [[0]] pts", "領先") and zh.good("lead of [[0]] pts", "領先 [[0]] 點")
    assert zh.good("CoinDesk", "CoinDesk")
    en = "+[[0]] USD on the $[[1]] paper book"
    assert zh.good(en, "在 $[[1]] 模擬帳本上 +[[0]] USD", TW)
    assert not zh.good(en, "在 $[[1]] 模擬帳本上 +[[0]] 美元", TW)
    assert not zh.good(en, "在 $[[1]] 的模擬帳本 +[[0]] USD", TW)
    assert not zh.good(en, "在 $[[1]] 模擬帳本上 +[[0]] USD", CN)


def test_the_shipped_phrase_book_keeps_every_rule():
    t = zh.load_phrases()
    assert len(t) > 2000
    for en, v in t.items():
        assert set(v) == {TW, CN}, en
        for lang in (TW, CN):
            assert zh.good(en, v[lang], lang), (en, lang, v[lang])


def test_no_model_and_no_key_anywhere():
    root = os.path.dirname(os.path.abspath(zh.__file__))
    for name in ("zh.py", "zh_live.py"):
        text = io.open(os.path.join(root, name), encoding="utf-8").read()
        for no in ("import anthropic", "api_key", "urllib", "import requests", "http.client", "import socket"):
            assert no not in text, (name, no)


def _live(tmp_path, monkeypatch):
    from engine15 import zh_live
    live, data, web = tmp_path / "live", tmp_path / "data", tmp_path / "web"
    for d in (live, data, web):
        d.mkdir()
    book = tmp_path / "book.json"
    book.write_text(json.dumps({"t": BOOK}), encoding="utf-8")
    monkeypatch.setattr(zh, "PHRASES", str(book))
    for k, v in (("LIVE", live), ("LOCK", data / "zh.lock"), ("LOG", live / "zh.log"), ("MISSING", live / "zh_missing.json")):
        monkeypatch.setattr(zh_live, k, str(v))
    monkeypatch.setenv("MIND15_SETUPS_WEB_DIR", str(web))
    return zh_live, live, web


def test_live_run_writes_maps_web_copies_and_counts_what_is_missing(tmp_path, monkeypatch):
    zh_live, live, web = _live(tmp_path, monkeypatch)
    (live / "page.json").write_text(json.dumps(DOC), encoding="utf-8")
    assert zh_live.main([]) == 0 and zh_live.main([]) == 0
    assert (live / "page.zh.json").exists() and (web / "page.zh.json").exists()
    assert json.loads((live / "zh_missing.json").read_text(encoding="utf-8")) == {"Nobody translated this line yet": 2}
    assert "page.json" in (live / "zh.log").read_text(encoding="utf-8")


def test_live_does_nothing_without_a_phrase_book(tmp_path, monkeypatch):
    zh_live, _, _ = _live(tmp_path, monkeypatch)
    monkeypatch.setattr(zh, "PHRASES", str(tmp_path / "none.json"))
    assert not zh_live.ready() and zh_live.main([]) == 0


def test_the_step_starts_it_only_on_the_server_and_never_under_tests(tmp_path, monkeypatch):
    from engine15 import live
    _live(tmp_path, monkeypatch)
    assert live.start_zh(log=lambda *a: None) is False                      # pytest is running: no process is started
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("MIND15_SETUPS_WEB_DIR")
    assert live.start_zh(log=lambda *a: None) is False                      # no served folder: not the server
