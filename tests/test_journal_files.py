# -*- coding: utf-8 -*-
"""journal_files: old days are packed without losing a byte, and every reader takes a packed day like a plain one."""
import gzip
import json
import os

from engine15 import discuss, journal, journal_files as jf, livecheck


def _day(d, day, n=3):
    lines = [json.dumps({"asset": "BTCUSDT", "i": i, "time": "%s 0%d:00" % (day, i), "price": 1.0 + i, "note": "é"}) for i in range(n)]
    raw = ("\n".join(lines) + "\n").encode("utf-8")
    with open(os.path.join(str(d), day + ".jsonl"), "wb") as fh:
        fh.write(raw)
    return raw


def test_pack_is_lossless_and_leaves_the_recent_days(tmp_path):
    raw = dict((day, _day(tmp_path, day)) for day in ("2026-11-10", "2026-11-27", "2026-11-28", "2026-12-12"))
    open(str(tmp_path / "2026-11-10.md"), "w").close()
    os.makedirs(str(tmp_path / "replay"))
    done, _freed = jf.pack(str(tmp_path), keep=14, today="2026-12-12", log=lambda *_: None)
    assert done == 2
    assert sorted(os.listdir(str(tmp_path))) == ["2026-11-10.jsonl.gz", "2026-11-10.md", "2026-11-27.jsonl.gz",
                                                 "2026-11-28.jsonl", "2026-12-12.jsonl", "replay"]
    with gzip.open(str(tmp_path / "2026-11-10.jsonl.gz"), "rb") as fh:
        assert fh.read() == raw["2026-11-10"]
    assert jf.pack(str(tmp_path), keep=14, today="2026-12-12", log=lambda *_: None)[0] == 0      # a second run does nothing


def test_a_copy_that_does_not_match_never_replaces_the_day(tmp_path, monkeypatch):
    _day(tmp_path, "2026-11-10")
    monkeypatch.setattr(jf, "_sha", lambda path, opener: path)                                   # never equal
    assert jf.pack(str(tmp_path), today="2026-12-12", log=lambda *_: None) == (0, 0)
    assert os.listdir(str(tmp_path)) == ["2026-11-10.jsonl"]


def test_readers_take_packed_days(tmp_path, monkeypatch):
    for day in ("2026-11-10", "2026-12-12"):
        _day(tmp_path, day)
    before = journal.read_day("2026-11-10", str(tmp_path))
    jf.pack(str(tmp_path), today="2026-12-12", log=lambda *_: None)
    assert journal.read_day("2026-11-10", str(tmp_path)) == before and len(before) == 3
    assert journal.read_day("2026-11-11", str(tmp_path)) == []
    monkeypatch.setattr(discuss, "JOURNAL_DIR", str(tmp_path))
    assert discuss.days() == ["2026-11-10", "2026-12-12"]
    assert [d for d, _p in livecheck.day_files(str(tmp_path))] == ["2026-12-12", "2026-11-10"]
    assert livecheck.read_calls(str(tmp_path))[2] == ["2026-11-10", "2026-12-12"]


def test_the_plain_file_wins_when_both_exist(tmp_path):
    _day(tmp_path, "2026-11-10")
    with gzip.open(str(tmp_path / "2026-11-10.jsonl.gz"), "wb") as fh:
        fh.write(b"old\n")
    assert jf.day_files(str(tmp_path)) == [("2026-11-10", str(tmp_path / "2026-11-10.jsonl"))]
    assert len(journal.read_day("2026-11-10", str(tmp_path))) == 3
