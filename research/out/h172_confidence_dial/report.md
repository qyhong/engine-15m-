# H172: a confidence dial on the centred Lead of BTC and ETH (history test)

Registered 12 Dec 2026, 07:30 UTC (`research/HYPOTHESES.md`, H172), before any code or number. Run 12 Dec 2026 on the
laptop with `research/h172_confidence_dial.py`; the dial is the paper mind's own code (`engine15/dial_mind.py`).
Numbers: `results.json`. Trades: `trades_base_*.csv`, `trades_dial_*.csv` (`k_in` = the dial when the entry was decided).

**Verdict by the registered rule: "not shown to help".** One of the four pass conditions holds, three do not. All of it
is history that has been read many times; none of it is a forward result.

Words: **Lead** = P(up) - P(down) in points. **Strong call** = a Lead of 5 points or more either way. **Dial (k)** = the
number, 0.25 to 1, the Lead is multiplied by. **BASE** = the trail book on the centred Lead; **DIAL** = the same book on
the dialled Lead. **R** = the planned risk of one trade.

## Is it H133's Lead?

Yes. BASE has the same 3,758 trades as H133's committed files up to the span's end (BTC 1,807, ETH 1,951): 100% matched
on entry bar and side, with the same R. Span: first session with odds to 2026-11-24 04:30 UTC (the store's last row;
H133's own run went on to 30 Nov, so those six days are missing here, and so is the 5 to 9 Dec episode behind the idea).

## The four pass conditions

| # | Condition | BASE | DIAL | Holds? |
|---|---|---|---|---|
| 1 | Total R above BASE in both halves | h1 +16.7R, h2 -30.4R | h1 +4.7R, h2 -17.7R | **No** (first half 12.0R worse, second 12.7R better) |
| 2 | Paired weeks: mean difference at or below zero in at most 5% of 10,000 resamples | - | +0.8R in all over 356 weeks; 49.3% of resamples | **No** |
| 3 | Worst fall no deeper by more than 3R | -92.0R | -82.8R | Yes |
| 4 | Joined longs not more than 3R below BASE in either half | h1 +28.0R, h2 +44.5R | h1 +24.1R, h2 +42.0R | **No** (first half 3.9R below) |

Over the whole span the two books end at the same place: BASE -13.7R (3,758 trades), DIAL -12.9R (3,734). They share
3,609 setups; only 63 of 356 weeks differ at all.

## Does the premise hold: are calls made while the dial is low worse?

**Not shown.** The calls the dial counts (one a day and coin) were right 50.6% of the time when made with the dial below 1
(118 of 233) and 53.8% at 1 (1,239 of 2,303): 3.2 points worse, 90% range -9.6 to +3.2 with whole weeks resampled, which
includes zero. The halves disagree.

| Right, counted calls | dial below 1 | dial at 1 |
|---|---|---|
| whole span | 50.6% (233) | 53.8% (2,303) |
| first half | 48.0% (177) | 55.0% (1,235) |
| second half | 58.9% (56) | 52.4% (1,068) |
| holdout | 56.2% (16) | 51.6% (279) |
| BTC | 54.8% (93) | 53.0% (1,165) |
| ETH | 47.9% (140) | 54.7% (1,138) |

Not registered, added beside it: over EVERY strong call (heavily overlapping) the rates are 51.3% (6,605) against 55.3%
(39,550), lower in both halves (50.0 / 54.7, then 54.0 / 56.2); 4.1 points worse, 90% range -8.8 to +0.4 (this range was
added after the rates had been seen). So there may be a small effect in the registered direction, but it does not clear
its own noise, and calls made with the dial low were still right about half the time, not mostly wrong.

BASE's own setups by the dial at their entry (also not registered): below 1, 496 setups, -19.6R (first half -20.2R,
second +0.6R); at 1, 3,262 setups, +5.9R (first +36.8R, second -30.9R). Again only the first half points the idea's way.

## Why it changes so little

- The dial was below 1 on 10.2% of BTC's and 12.0% of ETH's sessions (first half 13.2% / 16.9%, second 7.3% / 7.3%), and
  at its floor of 0.25 on about 1%.
- With one counted call a day and a two-day half-life, the score barely reaches the 2.0 it needs: three wrong days in a
  row give 2.2, which fades below 2.0 again in 7 hours if nothing new is graded. So it flickers between 1 and low values.
- The trail book may not stay flat for long (a forced entry follows), so a smaller Lead mostly does not remove a trade:
  96% of BASE's setups are in DIAL too, at the same bar and side.

## Description only (decides nothing)

| Book | Trades | All | h1 | h2 | Holdout | Worst fall | Joined longs all (h1 / h2) |
|---|---|---|---|---|---|---|---|
| BASE | 3,758 | -13.7R | +16.7R | -30.4R | +2.7R | -92.0R | +72.5R (+28.0 / +44.5) |
| DIAL | 3,734 | -12.9R | +4.7R | -17.7R | +4.9R | -82.8R | +66.1R (+24.1 / +42.0) |
| A, pair | 3,752 | -1.6R | +16.7R | -18.3R | +0.9R | -79.6R | +73.7R (+26.8 / +46.9) |
| B, slow | 3,739 | +14.8R | +29.6R | -14.8R | -3.1R | -72.4R | +80.6R (+26.6 / +53.9) |

By coin, every setup: BTC BASE -9.2R, DIAL -2.4R; ETH BASE -4.5R, DIAL -10.6R.

The five-day variant B looks best here (+28.5R over BASE; 5.6% of resamples at or below zero). It was registered as
description that decides nothing. It is the better of two extra tries read on the same history, it is behind BASE in the
holdout, and it would miss the 5% line even on its own. Testing it would need its own registration, forward.

## Checks

- The paper mind's own path (its 12,000-row window) gives the same dial as this file on the last 2,000 sessions (largest
  gap under 0.0000001) and the same Lead to 0.002 points.
- The evidence store and the bars were read only (`engine-15m-q86/data`; its bars equal the main checkout's on every
  shared row). 301 weekly fits came from a copied cache, 54 were refitted.
- Choices the registration left open: weeks run Monday to Sunday UTC, and every calendar week from the first exit to the
  last is in the resampling, also those without a trade (their difference is zero).
