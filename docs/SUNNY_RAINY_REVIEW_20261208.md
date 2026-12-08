# Can Mind 15 tell a sunny day from a rainy day? Review, 8 Dec 2026

Review only. Nothing was run, changed, registered or deployed for this note.

## Like I'm 4

- The helper used to say "rain" almost every day. It rained a lot lately, so it looked clever.
- We found why: one card (Support and resistance) was stuck on "rain". We built a fix so it looks at the clouds first (H133).
- With the fix the helper says "rain" about half the time, not nearly always. That part is shown.
- But nobody has yet checked the real question: **when it says "sun", is it sunny more often than usual, and when it
  says "rain", is it rainy more often than usual, and does it beat a parrot that only repeats yesterday's weather?**
- The paper test since 3 Dec cannot answer it. It only saw rainy days and only said "rain".

**So: the task is half done. The stuck card is fixed. "Skill or luck" is still open.**

## What is shown (from the files)

| What | Where | What it says |
| --- | --- | --- |
| Live, 10-26 Nov | docs/CHARTER.md, cards post-mortem | The Lead leaned short in 98% of sessions and was right 66% (BTC) / 64% (ETH). Price fell in 68% / 66% of sessions. **The same as always saying "down".** The size of the Lead said nothing. |
| The cause | H133 "Why", research/out/diag_metals_oil | The Support and resistance card leaned down on 92% of BTC/ETH sessions in history (99-100% live). The Lead was short 63% of the time. |
| The fix on history | H133 result | Card leans down 52-55%, Lead short 54%. Members' book, both sides: +44.0R to +72.9R, better in both halves. Strong-call hit rate 53.9% and 55.9% in the two halves. |
| Old Setups book, sides against a coin | H81b (22 Nov) | All eight markets together: a little better than a coin (p = 0.034, one of seven tests, not blind). **BTC and ETH alone: not different from a coin (p = 0.13); second half p = 0.49.** |
| Old Setups book, odds shifted in time | H80 | Not different from the same book with its odds moved to the wrong dates (p = 0.11). On BTC and ETH in the second half the real book did worse than the shifted one. |
| Where the old book's money came from | H65 | With the market's own 30-day move: plus. Against it: minus. Longs +184R, shorts -162R in mostly rising markets. |
| Shorts of today's trail book | H145 | All shorts on history: -97.6R. No Lead bar made them hold in both halves. |

## What is NOT shown

1. **No dumb-rule comparison for the centred Lead.** H133 compared the fix with the old engine, not with "always say
   down" or "say whatever the last 30 days did".
2. **Up calls and down calls were never scored apart** for the centred Lead. One pooled hit rate (about 54-55%) with no
   "usual weather" number beside it.
3. **No shuffle test of the centred Lead or of the trail book.** H80-H86 were on the old targets book, the old Lead,
   and stop at Nov 2025.
4. **Up years and down years were not read apart.** Only two halves.
5. **The newest year is the weak spot.** Strong-call hit rate from 11 Nov 2025 on: 55.0% before the fix, 51.9% after.
6. **Members take longs only.** On longs alone history reads +86.6R today against +72.5R centred (H134, H135).
7. **The live paper book cannot tell.** `m_centred_trail`: 8 trades, +4.95R, all shorts, falling market, both books
   short on both coins. Scoreboard: "too few (8 of 30)". An always-short parrot would have the same record.

## Where the swap stands (read at 11:30 UTC, 8 Dec)

- Commit 6ba3420 (think15-v5.2.17, owner: "Yes, swap now") is on origin/main.
- The box still ran think15-v5.2.16 (commit 5803c02, deployed 06:52 UTC). The swap was not live yet.
- The paper centred Lead at that time: about -0.8 on both coins (short, small).
- HANDOFF.md, docs/CHARTER.md and docs/RISK_RECOMMENDATIONS_20261208.md still say "kept off, look again 8 Mar 2027".
  They need one line each once the deploy is done.

## The next step (one recommendation)

**A "weather score" for the centred Lead on history. Register it first, then run it.**

What it does: take every strong call of the centred Lead on BTC and ETH (Lead at or beyond 5 either way), from the
start to 30 Nov 2026, and the same 24-hour up/down grade H133 used. Then:

- A. Score up calls and down calls apart, each beside the usual share of up and down days.
- B. Score two parrots on the very same rows: "always down" and "follow the last 30 days".
- C. Slide the Lead to the wrong dates (at least 30 days away, 10,000 times, as H80 did) and score it again.
- D. Show it per calendar year, with rising years and falling years apart.

Rule, written before any number:

- **"Not luck on history"** only if ALL hold:
  1. Up calls right more often than the usual share of up, and down calls right more often than the usual share of
     down, in the first half AND the second half.
  2. The Lead's hit rate is above the better parrot's on the same rows, in both halves.
  3. Where the Lead disagrees with the 30-day parrot, the Lead is right more than half the time, in both halves.
  4. The real hit rate beats the date-shifted Lead at p of 0.01 or less overall and 0.10 or less in each half.
  5. Points 1 and 2 also hold on rising years pooled and on falling years pooled.
- **"Luck, or not shown"**: anything else. Said per point, so we see which part fails.
- Wording either way: "on history", never "proven". History has been looked at many times and the last year was
  already read by H133.

Time: about 15 to 20 minutes on the research server (H133's crypto refits took 521 s there; the scoring is seconds).
On the laptop it cannot run today: the reading cache is not on the laptop. Rebuilding it there was not timed.

## Two alternatives

- **B. A forward read of the live centred Lead, rule fixed now.** Count days, not trades: read once there are at
  least 20 days with a strong up call and 20 with a strong down call. Same points 1 to 3. No computing now; about two
  to three months of waiting (near the 8 Mar 2027 date already set). The only clean evidence, but slow, and it needs
  the market to turn up at least for a while.
- **C. A coin test on the book that is live now** (H81b's design, on the centred trail book's trades: each trade's
  side against a side drawn from its own recent mix, and against a coin). "Not luck": p of 0.01 or less overall and
  the same sign on BTC+ETH in both halves. Needs the trail exits added to the replay code first: about half a day of
  work, then minutes to run. It tests the trades, not the calls, so it mixes the exits in.

## Files

- research/HYPOTHESES.md: H133, H134, H135, H145, H65, H80-H89, H81b, H82b
- research/out/h133_centred_prior/ (result.json, run.log, trades_*.csv)
- research/out/queue/H80, H81b, H82b, H85, H86 (report.md)
- docs/CHARTER.md (26 Nov cards post-mortem; 8 Dec notes), docs/RISK_RECOMMENDATIONS_20261208.md, HANDOFF.md
