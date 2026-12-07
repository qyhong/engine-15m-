"""Plan M3 (8 Dec 2026): the reading cache's key hashes only the CFG keys the reading files name.
A version bump or a book-only setting must not rebuild the cache; a setting the readings use must."""
import copy

from engine15 import evcache
from engine15.config import CFG


def _sig_with(monkeypatch, key, value):
    cfg = copy.deepcopy(CFG)
    cfg[key] = value
    monkeypatch.setattr(evcache, "CFG", cfg)
    return evcache.code_signature()


def test_version_bump_keeps_the_key(monkeypatch):
    base = evcache.code_signature()
    assert _sig_with(monkeypatch, "version", "think15-v9.9.9") == base


def test_book_only_settings_keep_the_key(monkeypatch):
    base = evcache.code_signature()
    for k in ("size_by_stop", "monthly_support", "stop_units", "risk_per_trade", "idle_max"):
        if k in CFG:
            assert k not in evcache.reading_cfg(), k
            assert _sig_with(monkeypatch, k, "changed-for-test") == base, k
    assert _sig_with(monkeypatch, "a_new_book_key_nobody_reads", 1) == base


def test_reading_settings_change_the_key(monkeypatch):
    base = evcache.code_signature()
    for k, v in (("shock_ratio", 99.0), ("birth", "2021-01-01"), ("train_step", 7), ("htf_bias", "x")):
        assert k in evcache.reading_cfg(), k
        assert _sig_with(monkeypatch, k, v) != base, k


def test_a_key_is_kept_when_any_reading_file_names_it():
    cfg = {"alpha": 1, "beta": 2, "gamma": 3, "version": "v"}
    texts = ['x = CFG["alpha"]', "y = cfg.get('beta')", 'meta = {"version": 1}', "gamma is only a word"]
    assert evcache.reading_cfg(texts, cfg) == {"alpha": 1, "beta": 2}
