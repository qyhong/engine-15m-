# Mind 15: look-back on 1-8 Dec 2026

Sources: git log, `out/deploy_log.jsonl`, `research/HYPOTHESES.md` (H123-H148), `engine15/config.py`,
`docs/CLOSED_LOOP_AUDIT.md`, `docs/RESTORE.md`, `research/out/rl_diag/RL_DIAG_20261207.md`. Times are UTC.

Words used: **R** = the money risked on one trade (+2R = won twice the risk). **Book** = one paper account.
**Vault** = the system that places real orders for VIP members by copying the BTC/ETH Setups book.
**History** = replay on old prices. A good replay is not proof. Nothing here has a proven edge.

## The week in five lines

- 76 commits, 9 deploys, 4 new versions. Every deploy ran the full tests (2,096 rising to 2,173 passed).
- Only one change touched what the vault copies: ETH moved to the trailing-stop book (3 Dec).
- 26 ideas were written down before testing. 6 passed their own rule. 17 failed. None changed the vault's book.
- Two deploys failed on slow tests, one restart landed in your quiet window, one push is still stuck.
- Biggest open risk: the vault has no limit on how far a member's account may fall.

## 1. What went live

| Version, date | What it does | Vault? |
|---|---|---|
| v5.2.13, 3 Dec 08:49 (`012a5e6`) | ETH's Setups book is now the trailing-stop book, like BTC. New paper book `m_centred_trail`. Gold/silver vault path built, switched OFF. | **Yes**: ETH |
| v5.2.14, 3 Dec 18:24 (`d48c697`) | Gold and silver wait at most 24 hours after a trailing-stop exit. | No |
| v5.2.15, 6 Dec 21:49 (`e300570`) | Gold and silver follow the 4-hour trend and never open against it. | No |
| v5.2.16, 7 Dec 13:20 (`2c6b3a2`) | BTC/ETH main paper books: a stop-out loses about 2%, and no new short just above a monthly average. | No |
| no version, 7 Dec 19:49 and 22:34 (`f3cc410`, `cac5c68`, `ee36e63`) | Three Telegram alarms: book doing worse than history, a slow 15-minute run, an overconfident market. Alerts only. | No |
| paper only, 1-2 Dec | New paper books `b_trail_tw`, `m_year`, `m_year_trail`, `b_trail_ema10`. | No |

Honest notes on these:
- v5.2.14 went live on your rule. Its test (H137) said history was worse: -31.4R against +17.1R for the old wait.
- v5.2.15 passed its test (H138: +52.5R against -31.4R). At a higher fee (0.05% a side) it still loses in both halves.
- v5.2.16: only the "no short" part passed (H141). The sizing part failed its rule, and the pair was added up after
  the result. These books still lose on history (-79.0R before, -35.6R after).

## 2. Tested and dropped

- H126 add on a bounce: worst fall 239R against 122R.
- H127 add after the bounce turns: worst fall 225R against 122R.
- H128 same with a tight stop: -107.5R.
- H129 limit order at a further level: -101.3R.
- H130 gold/silver for members: -0.6R on 85 joins in 6.8 years.
- H131 BTC's Lead bar picked on old data: -15.1R on newer data. (ETH's 7.0 held.)
- H132 sharper card trust: all three checks failed.
- H134 centred cards on BTC only: +73.5R against +86.6R today.
- H136 looser gold/silver bar: none holds after fees.
- H139 gold/silver grid and fade: -$15,780; lost in every part.
- H140 more long rules: pullback -77.3R; the best one subtracts when added.
- H142 grid only in flat trend: every cell loses in every half.
- H143 brake after losses: best cut the fall 24%; 25% was needed.
- H144 skip longs in a falling market: kept 24.3R; 27.5R was needed.
- H145 stricter bar for shorts: +11.6R overall but -5.8R in the first half.
- H146 gold/silver without the size floor: $680 behind; $500 was allowed.
- H147 RL (the self-learning AI books): last year the plain trend rule beat it (BTC +6% against -13%). No retrain.

Passed their rule, all still paper or waiting: H123 full replay (-72.3R to +29.8R), H124 (-85.8R to +137.9R, about
zero in the last year), H133 centred cards (+44.0R to +72.9R), H135 (today's member path holds: +86.6R on 496
trades, but -9.1R in the last year).

## 3. What went wrong

1. **Two deploys failed on slow tests (7 Dec).** The laptop was doing heavy research while the deploy tests ran. The
   suite took 54 minutes and two timing tests ran out of time. Cost: two reruns. Fix: longer limits in those
   tests only (`ee36e63`). Lesson: no heavy jobs while a deploy tests.
2. **Restart inside your quiet window, 19:49:42 on 7 Dec.** No harm was reported. This project did not know the rule
   until the AI Trading session relayed it afterwards. The 1 Dec 03:54 deploy was inside a window too. Fix: `deploy.sh`
   now waits the window out (`ad57f6d`).
3. **Research files went missing.** The Phase 4 RL input files are gone from the laptop and the box. H147 could not
   run as planned and used an old report instead; the "longs only" question was never answered. Lesson: files a
   later check needs are in neither git nor the backups.
4. **A git push was blocked (8 Dec).** A safety check flagged "sensitive information". It was not bypassed. Two
   commits (`ad57f6d`, `b9891ce`) are still only on the laptop, so the members' alarm, the faster cache and the
   restore-tool fix are not live.
5. **Quick tests misled twice.** H123's first quick replay said "worse" (-114.2R); the full replay said the
   opposite. H129 read the Lead one bar late (found on 3 Dec; its verdict stood). H135's rule compared unequal time
   spans. Lesson: do not act on a quick replay.
6. **Three commits rewrote whole files** (line endings changed: `e300570`, `cac5c68`, `2c6b3a2`). `backtest.py`
   shows 1,045 changed lines for a small real change. Cost: a money-path diff cannot be checked by eye. Fix to do:
   pin line endings in `.gitattributes`.
7. **New paper books broke old tests** (`c7edfc8`, `8a93cb2`, `e7a83c8`): tests relied on the order of the book list.
8. **The "read first" notes fell behind.** `CLAUDE.md` still says v5.2.12. `THOUGHT_PROCESS.md` was last edited
   24 Nov, `HANDOFF.md` 1 Dec, `docs/CHARTER.md` has no December entry.
9. **Small slips, no damage:** a mistyped `rmdir tools` (refused, folder not empty); helper agents hit a rate limit.

## 4. What worked well

- **Rule first, number second.** All 26 ideas were registered before computing. Failures were reported as failures.
- **Changes to the plan were said out loud** (H147's missing files, H125's change, H141's added pair).
- **Golden tests** (fixed bars that must give the same trades) stayed green and were never rewritten.
- **Full tests and a receipt for every deploy.** A test also caught a real bug before it ran (`5846fb0`).
- **Paper first.** Passed ideas went to paper books, not to the vault.
- **The closed-loop audit** found the gaps and got first numbers: 19 member entries cost about 0.01R each; joining
  late is what costs.
- **Restore drill** on a backup copy found two traps before a real emergency.

## 5. Honest scorecard

- Registered: 26 (H123-H148). Graded: 24. Passed: 6. Split: 1 (H131). Failed: 17. Not graded: H125 (waits for live
  trades) and H148 (a measurement).
- Reached a live paper book: 2 (H138, H141). Reached the vault's book: 0.
- 51 of 76 commits were research. About two thirds of the week went to things that did not reach any book.
- Not waste: 17 ideas were stopped before they could cost money. But nothing this week made the members' path
  better, and that path lost 9.1R in the last year of history.

## 6. Open risks and loose ends

1. **No fall limit in the vault.** H148: about one year in twenty falls 19R. That is about 19% of an account at 1%
   risk per trade, 37% at 2%. Your decision, with the AI Trading session.
2. **The centred-cards swap (planned 8 Dec) waits for your final yes.** It is built and OFF. It changes the Lead the
   vault filters on. Members take longs only, and on longs history was lower with it: +72.5R against +86.6R (H134).
3. **Two commits not pushed**, so the members' alarm is not live.
4. Exit fills are not measured yet; all 19 fills seen are shorts.
5. One server. A cache rebuild made a step take 696 s; the vault stops joining after 30 minutes.
6. Restore has never been drilled on the live box. Gold/silver for members is built and OFF.
7. The 6 Dec deploy receipt names commit `e300570` with another commit's title. Check which is on the box.
8. Dated: 10 Dec charter review and second check of the trail book; S&P contract switch about 10 Dec, oil about
   17 Dec; H121 graded 29 Dec; RL first read 7-8 Jan.
