# Closed-loop audit of Mind 15 (7 Dec 2026)

The owner asked (7 Dec 2026) for the engine to be reviewed as a closed-loop system: predict, act, measure, diagnose,
correct, validate, repeat. This file records what already closes the loop, what is still open-loop, and a ranked list
of fixes. It changes nothing by itself. Every fix that touches the books the vault copies is the owner's decision,
and goes through a registered hypothesis, history, and paper first.

Scope. Mind 15 is a paper engine: it holds no exchange key and sends no order. The orders are placed by the site's VIP
vault, which copies the BTC/ETH book `b_trail_setups` through `engine15/vault_feed.py`. So the "inner loop" in the
owner's brief (fills, slippage, rejected orders, exchange outages) sits mostly in the vault, which the AI Trading
session owns. That part is marked "vault" below and was asked of that session on 7 Dec 2026.

## 1. What already closes the loop

| Area | What exists | Where |
| --- | --- | --- |
| Model refit from live results | Every voice is refitted once a week on graded history; card trust is re-weighted from how each card has been graded | `CFG["refit_every"]` 672, `engine15/live.py` THINK step |
| Probability calibration (measure) | "When the engine says 60%, does it happen 60% of the time?" on live journal lines, re-graded with the engine's own barrier rule; weekly Telegram card and `/calibration` | `engine15/livecheck.py`, `telegram_notify.calibration_card` |
| Skill per horizon | Weekly live skill report | `reports.horizon_skill_weekly` |
| Paper vs history | Every book judged on live trades only; a verdict card at 30 trades | `out/live/scoreboard.json`, `telegram_notify` (30-trade verdict) |
| Stale data | Prices stopped (3 bars missing while the group is open), feed silent (a card with no read), engine quiet (no page update) | `engine15/feed_watch.py`, `livecheck` DATA HEALTH, `telegram_notify` |
| Look-ahead protection | Closed bars only; higher timeframes through `data.htf_on_15`; a test that fails if evidence reads the future | `tests/test_engine.py::test_evidence_never_reads_the_future` |
| Honest fills | Metals and oil fill one bar later than the decision; costs per market (crypto 0.10% a side, taker) | `CFG["fill_delay"]`, `CFG["asset_cost"]`, `CFG["cost_side"]` |
| Per-trade risk | New trades sized so a stop-out loses about 2%; BTC/ETH main books by the stop since v5.2.16 | `CFG["risk_per_trade"]`, `backtest.leverage`, `backtest.size_by_stop` |
| Total risk cap | If every open main-book stop hit at once, at most 10% of total equity; a new entry is shrunk or skipped | `CFG["risk_cap_pct"]`, `live.py` |
| Anti-whipsaw | Enter at 5 pts, flip only at 10 pts against, higher bar in shocks, release guard, trail wait, fast-trend rule (metals) | `CFG["theta_enter"]`, `theta_flip`, `theta_enter_shock`, `release_guard` |
| Trade-level warnings | Give-back from the best price and adverse-move cards on open setups | `telegram_notify.giveback_update`, `adverse_update` |
| Change control | Hypotheses registered before any number; shadow books on paper first; golden money-path tests never rewritten; full test suite before a deploy; deploy receipt; restore procedure | `research/HYPOTHESES.md`, `engine15/shadows.py`, `tests/test_money_path*_golden.py`, `tools/deploy.sh`, `DEPLOYED.json`, `docs/RESTORE.md` |
| Vault-side join filters (vault) | Lead above 5 in the setup's direction; skip a FORCED setup after a losing first stop; members long only | AI Trading session |

## 2. What is still open-loop

Ranked by possible money impact. "Measured" means a number this project already has.

1. **Real fills are never compared with the paper book.** The book assumes a fill at the bar's close (BTC/ETH early
   entry) or the next open, plus a flat fee. Nothing feeds the members' real fill price, fees and slippage back into
   Mind 15. This is the plainest "simulation is not reality" gap. The cost sensitivity is measured: in H138/H141 many
   results that are positive at the engine's cost turn negative at 0.05% a side. Where the data is: the vault (asked).
2. **No brake when a book is losing more than history says it should.** Sizing is per trade and there is a 10% total
   risk cap, but no rule reacts to the book's own drawdown or a losing run. History falls are deep: the BTC/ETH main
   books with F1+F3 fell 66% at worst; the metals with BC 63%. Only the paper books do this; the members' real limits
   are the vault's (asked). A brake can also cut a recovery short, so it must be tested on history before it is used.
3. **Measured but not acted on.** Calibration, skill per horizon and the 30-trade verdicts are reported, but no alarm
   says "live results are outside what history allows". A live run is compared with history by eye only. There is no
   rule that separates a normal losing run from a structural change (minimum sample, a band from history's own runs).
4. **Single box, slow steps.** One burstable EC2 box runs everything. A cache rebuild makes a step take about 11
   minutes (696 s on 7 Dec); the vault stops joining after 30 minutes. "Engine quiet" fires on page age, but there is
   no warning on a slow step before members are affected, and no second box.
5. **Volatility forecast not checked.** The barrier is 1.5 x ATR14 (1h). Nothing compares the volatility the stop
   distance assumes with the volatility that followed.

## 3. Ranked fixes (proposed, none built)

| # | Fix | Touches real money? | Size |
| --- | --- | --- | --- |
| A | **Fill check.** A read-only report: each member fill vs the book's entry, stop and exit, in % and in R; monthly slippage per coin; re-run the main H-tests at the measured cost. Needs a fills export from the vault. | No (read only) | Small, once the export exists |
| B | **Drift alarm.** For each live book, a band built from history's own 30-trade runs (R per trade, win rate, fall). A Telegram card when the live run leaves the band. Alert only, no automatic change. Calibration gets the same treatment. | No (alert only) | Small to medium |
| C | **Drawdown brake, tested first.** Register an H-test: halve size (or pause new entries) after the book falls X% from its peak or after N losing trades, resume on a stated rule; graded on both halves and the holdout. Live only on the owner's word. | Yes, if made live | Medium |
| D | **Slow-step warning.** A card when a step runs past 10 minutes, and a rule that config deploys wait for BTC/ETH to be flat or far from an exit (already the practice; make it a check in `tools/deploy.sh`). | No | Small |

Deliberately not proposed:
- A model that retrains and deploys itself. Promotion stays: hypothesis, history, paper, the owner's word.
- An execution controller inside Mind 15. Mind 15 sends no orders; execution belongs to the vault.
- Raising size or signal sensitivity to win back losses.

## 4. Vault side (the AI Trading session's answer, 7 Dec 2026, from vault main e0ddc27; read only, no member figures)

| Area | Status | What the vault does |
| --- | --- | --- |
| Fill tracking | PARTIAL | Since 24 Nov each join's entry fill (Binance average price and quantity) is recorded, but nothing uses it. Exit fills are kept as exit records, not as slippage. Fees not recorded. Slippage against the book's entry, stop or exit is not computed or reported. |
| Per-account limits | EXISTS, one gap | Leverage ceilings (overall and per coin), per-order and per-coin size caps, a daily loss brake (% of balance), a refusal when the stop is wider than 1/(2 x leverage), no entry when the stop is too close to liquidation. **No max-drawdown limit** (only the daily brake). |
| Kill / pause | EXISTS | Kill levels 1-3, manual (owner or CLI), only ever stop trading. Members can pause themselves. Automatic pause per member on a second rejected join, an unknown entry state, a failed or lost protective stop, or quantity found without a resting stop. Exits are reduce-only. |
| Stale or bad book | EXISTS | A book older than 30 minutes, or an older stamp replayed, is refused; unknown keys are refused; joins only inside the entry window or near the entry, never past T1; on a fast flip the exit goes first. |
| Exchange problems | EXISTS | Rejections counted (the second pauses the member), partial fills handled, retries with back-off, exchange quantity reconciled against the vault's, a missing stop pauses and alarms. A separate scheduled exchange-side stop check is queued, not built. |
| Alerts | EXISTS | Router alarms to a log on the SG box plus a Telegram ping (counts and times only). |

What this changes in section 2:
- Gap 1 (fills) stands: the entry fills are recorded but never compared; exit slippage and fees are not recorded.
  An entry-only export (coin, side, slippage in bps; about a dozen joins since 24 Nov) is easy, and needs the owner's
  word before anything leaves the box. Exit slippage needs a new record on the vault side.
- Gap 2 (drawdown): the members have a daily loss brake but no drawdown limit, so fix C is relevant to them too.
- The execution inner loop the brief asks for (rejections, partial fills, stale books, reconciliation, kill and pause,
  reduce-only exits) largely exists in the vault already.

## 5. Progress

- **C (7 Dec 2026): tested, none passes.** H143 (research/HYPOTHESES.md): on the members' 496 history longs, no brake
  (half or pause, after a 10R fall or after 3-4 losses in a row) cut the worst fall by 25% while keeping 80% of the R
  in both halves. Half size after 3 losses was the closest (more R, fall 10% smaller). Not proposed for the vault.
- **B (7 Dec 2026): built, not deployed.** `engine15/drift_watch.py` with `engine15/drift_bands.json`
  (research/build_drift_bands.py); one Telegram card when the vault book's last 20 BTC/ETH trades fall below history's
  5th percentile in R or share won, one when both are back above the 10th. On history the unfiltered book (both sides,
  no Lead bar) sums -72R over 3,801 trades (shorts -98R, longs +25R), so the band is that of a weak book; the members'
  Lead bar is what makes their history positive (H135). Tests: tests/test_drift_watch.py.
- **A, first read (7 Dec 2026): entry fills vs the book's entry.** One-off export by the AI Trading session on the
  owner's yes (19 member joins, coin, side and bps only; /data/research_scratch/fills/entry_slippage.csv on the box).
  All 19 are shorts (members were not yet long-only); 12 setups. Against the book entry, positive = worse for the member:
  setups opened from 24 Nov (the export's start) 14 joins, mean +1.8 bps, median +3.5 bps; the 5 joins of setups opened
  20-23 Nov and joined later average +31.9 bps (late joins, by the vault's own join window, not exchange slippage). At a
  typical stop about 300 bps away, +3.5 bps is about 0.01R. The paper book books its entry at the deciding close and
  charges 10 bps a side for fee and slippage together, so on these entries it is not optimistic. Too few to be sure;
  exits (stops in a fast move) and longs are not in the sample; the execution-only gap (fill vs the price at the join's
  decision) is asked for.
- **A, execution only (7 Dec 2026).** The same 19 joins, fill vs the price at the vault's join decision: mean -2.0 bps,
  median +1.2 bps, 10 of 19 worse, range -40.8 to +25.4 (BTC median +6.3 on 14, ETH -12.8 on 5). In 16 rows the decision
  price is the book's entry; the three late joins of 20-21 Nov are +175.3 / +12.8 / +40.1 bps against the entry but
  -12.6 / +6.9 / +11.3 against the decision price. Reading: on these entries the exchange itself costs about nothing on
  average and a few bps either way per fill; what costs the member is joining late, which the vault's join window allows.
- **D (7 Dec 2026): built.** `telegram_notify.slow_update`: one card when a 15-minute run has not written its page 10
  minutes after its close, one when it lands (tests/test_slow_run.py). Restarts keep out of the owner's quiet windows
  (15 minutes either side of 00/04/08/12/16/20 UTC).
- **B on the members' trades (8 Dec 2026): built.** `engine15/members_view.py` replays on paper which BTC/ETH setups the
  members' join rule takes (longs, Lead strictly above 5.0 BTC / 3.0 ETH, the FORCED skip after a losing first stop; the
  rule as the AI Trading session read it from the live vault on 8 Dec) and alarms on their last 20 joined trades against
  the same rule's history (engine15/members_bands.json, research/build_members_bands.py: 493 trades, +86.0R; low below
  -9.1R or 30% won). The join-price checks (window, 0.35R, limit) are left out. Tests: tests/test_members_view.py.
- **Crash test (8 Dec 2026, H148).** On the members' history, one year in twenty falls about 19R from a peak; a 20R fall
  has happened once. The vault has no maximum-drawdown limit: numbers for the owner and the AI Trading session.
- **A, exits (8 Dec 2026).** The owner said yes in the AI Trading session; that session built the exit fills record
  (price meant vs got, fee) behind a switch that installs OFF. Once its export runs, exit slippage joins this section.
