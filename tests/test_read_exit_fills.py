"""H149's reader of the vault's exit-fills export (research/read_exit_fills.py), on small synthetic files."""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from research import read_exit_fills as ref  # noqa: E402

HEAD = ["coin", "side", "exit kind", "trade opened utc", "exit utc", "meant price", "avg price",
        "slippage_bps_positive_worse", "fee bps of notional"]


def write(tmp_path, rows, head=HEAD, name="fills.csv"):
    p = tmp_path / name
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return str(p)


def row(slip, fee, kind="STOP", side="LONG", coin="BTC", opened="2026-12-08T05:00:00Z", meant=100000, avg=""):
    return [coin, side, kind, opened, "2026-12-08T09:00:00Z", meant, avg, slip, fee]


def test_paper_cost_matches_the_config():
    from engine15.config import CFG
    assert ref.PAPER_BPS == CFG["cost_side"] * 1e4


def test_verdict_lines_fixed_in_advance():
    assert ref.verdict(29, 3.0) == "too few to read"
    assert ref.verdict(30, 25.01) == "worrying"
    assert ref.verdict(30, 25.0) == "worse than paper but under the line"
    assert ref.verdict(30, 10.0) == "within what the paper book assumes"
    assert ref.verdict(30, -2.0) == "within what the paper book assumes"
    assert ref.verdict(30, None) == "too few to read"


def test_groups_means_unknowns_and_hand_check(tmp_path):
    rows = [row(2, 4.5) for _ in range(28)] + [row(150, 4.5), row("", "")]
    rows += [row(1, 4.5, kind="TRAIL", side="LONG"), row(0, "", kind="CLOSE", side="SHORT", coin="ETHUSDT")]
    res = ref.read(write(tmp_path, rows))
    a = res["all"]
    assert a["n"] == 32 and a["n_known"] == 30
    assert abs(a["unknown_share"] - 2 / 32) < 1e-3
    assert a["cost_mean_bps"] == 11.4                                     # (28 x 6.5 + 154.5 + 5.5) / 30
    assert a["verdict"] == "worse than paper but under the line"
    g = res["groups"]["STOP LONG"]
    assert g["n"] == 30 and g["slip_median_bps"] == 2.0 and g["fee_mean_bps"] == 4.5
    assert res["groups"]["CLOSE SHORT"]["unknown_share"] == 1.0
    assert [h["slip"] for h in res["over_100bps"]] == [150.0]
    assert a["r_at_300bps"] == 30 and a["r_own_stop"] == 0


def test_cost_in_r_at_the_trades_own_stop(tmp_path):
    d = tmp_path / "live"
    d.mkdir()
    with open(d / "shadow_trades_b_trail_setups_BTCUSDT.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t_in_ms", "side", "p_in", "stop0"])
        w.writerow([ref._ms("2026-12-08T04:45:00Z"), 1, 100000.0, 98000.0])    # a 200 bps stop, long
        w.writerow([ref._ms("2026-12-08T04:45:00Z"), -1, 100000.0, 101000.0])  # a short: not this trade
    rows = [row(16, 4, opened="2026-12-08T05:00:00Z"),                         # joined 15 min after the setup opened
            row(16, 4, opened="2026-12-08T07:00:00Z")]                         # no book trade within 60 min: 300 bps
    res = ref.read(write(tmp_path, rows), str(d))
    a = res["all"]
    assert a["r_own_stop"] == 1 and a["r_at_300bps"] == 1
    assert abs(a["cost_r_mean"] - (20 / 200 + 20 / 300) / 2) < 1e-4
    assert a["excess_bps"] == 10.0 and abs(a["excess_r_at_300bps"] - 10 / 300) < 1e-4
    assert a["verdict"] == "too few to read"


def test_worrying_and_in_between(tmp_path):
    res = ref.read(write(tmp_path, [row(22, 5) for _ in range(30)]))
    assert res["all"]["cost_mean_bps"] == 27.0 and res["all"]["verdict"] == "worrying"
    res = ref.read(write(tmp_path, [row(12, 5) for _ in range(30)], name="b.csv"))
    assert res["all"]["verdict"] == "worse than paper but under the line"


def test_empty_slippage_taken_from_prices_and_member_columns_ignored(tmp_path):
    head = HEAD + ["member", "qty"]
    rows = [row("", 5, side="LONG", meant=100000, avg=99900) + ["helix", "0.5"],     # a long sold 10 bps lower: worse
            row("", 5, side="SHORT", meant=2000, avg=2001) + ["roy", "3"]]           # a short bought 5 bps higher
    res = ref.read(write(tmp_path, rows, head=head))
    assert res["all"]["slip_mean_bps"] == 7.5 and res["all"]["slip_derived"] == 2
    assert sorted(res["ignored_columns"]) == ["member", "qty"]
    text = ref.report(res)
    assert "helix" not in text and "roy" not in text and "VERDICT" in text and "too few to read" in text


def test_missing_column_is_refused(tmp_path):
    p = write(tmp_path, [["BTC", "LONG", 3]], head=["coin", "side", "slippage_bps_positive_worse"])
    try:
        ref.read(p)
    except ValueError as e:
        assert "exit kind" in str(e) or "kind" in str(e)
    else:
        raise AssertionError("a file without the needed columns must be refused")


def test_main_prints_a_report(tmp_path, capsys):
    assert ref.main([write(tmp_path, [row(3, 4)])]) == 0
    out = capsys.readouterr().out
    assert "STOP LONG" in out and "at 300 bps" in out and "too few to read" in out
