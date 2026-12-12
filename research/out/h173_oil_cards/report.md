# H173. Oil is the weakest market: which cards mislead it, and does the centred Lead help? (12 Dec 2026)

Registered in `research/HYPOTHESES.md` (commit d30e4f6) before any number. Script: `research/h173_oil_cards.py`. All the
tables: `tables.md`. Every figure: `results.json`. Paper research on past prices; nothing live was changed.

Words: a **card** is one reading that votes on the Lead. **Lead** = odds of up minus odds of down, in points. **Right** = the
side the price touched first (1.5 x the hourly ATR, within 96 bars); 50% is a coin. Brackets are 90% ranges over whole
weeks (history) or whole days (forward). Calls near a futures contract switch are left out unless said.
First half = 27 Feb 2020 (the first call) to 7 Jun 2023; second half = to 9 Nov 2026; forward = from 10 Nov 2026.

## Short answer

1. **No card misleads oil in a stable way.** None of the voting cards is below 50% with its whole range in both halves.
2. **One card has a standing lean:** Support and resistance (`levels`) leans UP on 95% / 100% / 100% of sessions, by about
   +17 points (+14 in the forward days). It is not what makes oil weak: with it left out the Lead is right LESS often in both halves.
3. **The centred Lead fails all four checks: "not shown to help".**
4. **Oil is close to a coin for everything here.** The Lead as it is: 51.2% and 50.6%. "Always up" gave 51.8% and 50.7%.
5. **The page's 45.7% is mostly not the live record.** See "The 46%" below.

## The rebuild is sound

The laptop's replay gives H133's oil figures back exactly: the same 139,287 and 147,844 calls, the same right rates, the same
1,438 + 1,518 setups, the same summed R, for both Leads.

## Worst and best cards (WTI and Brent together, each card's own sign)

| card | first half | second half | forward | live as published | leaning up, first / second / fwd |
|---|---|---|---|---|---|
| `regime` (worst) | 48.5 (46.4-50.5) | 49.8 (47.9-51.7) | 55.7 (44.5-68.3) | 58.0 (45.9-71.8) | 5 / 1 / 0% (silent 29 / 33 / 70%) |
| `mavg` | 48.7 (47.0-50.4) | 50.4 (49.0-51.8) | 58.3 (53.2-63.4) | 57.6 (52.7-62.6) | 61 / 52 / 55% |
| `candles` | 49.1 (48.1-50.1) | 50.0 (49.1-51.0) | 51.6 (46.6-56.9) | 51.4 (46.1-57.0) | 46 / 60 / 77% |
| `oilvol` | 49.5 (47.7-51.4) | 50.1 (48.4-51.7) | 47.0 (39.3-54.9) | 45.8 (37.2-54.2) | 56 / 37 / 78% |
| `trendq` | 50.3 (49.4-51.3) | 50.5 (49.6-51.4) | 52.5 (46.9-58.0) | 52.4 (46.6-58.1) | 48 / 52 / 56% |
| `fib` | 50.5 (49.2-51.6) | 49.4 (48.2-50.6) | 47.2 (42.5-51.8) | 46.8 (41.7-51.7) | 53 / 48 / 66% |
| `kama` | 50.6 (49.5-51.7) | 50.2 (49.0-51.4) | 51.1 (45.1-56.8) | 50.1 (43.8-56.1) | 52 / 51 / 48% |
| `oilspread` | 50.8 (49.6-52.0) | 50.3 (49.8-50.9) | 48.9 (39.9-57.8) | 50.4 (40.7-59.6) | 50 / 48 / 0% |
| `setups` | 51.0 (49.5-52.4) | 50.8 (49.5-52.0) | 56.5 (47.9-64.3) | 56.8 (47.6-65.1) | 16 / 16 / 19% (silent on two thirds) |
| `levels` (best) | 53.2 (51.4-54.9) | 50.7 (48.9-52.5) | 51.1 (42.2-60.1) | 50.0 (40.8-59.7) | 95 / 100 / 100% |
| `owner` | silent | silent | silent | silent | - |
| the Lead | 51.2 (49.8-52.7) | 50.6 (49.1-52.2) | 49.5 (41.5-57.9) | 50.2 (42.2-59.1) | 73 / 83 / 89% |
| oil itself went up first | 51.8 (50.0-53.8) | 50.7 (48.9-52.5) | 51.1 (42.2-60.1) | | |

- "Misleads oil, and stable": **none** (pooled, WTI alone, Brent alone).
- "Wrong lately, not stable": `oilspread` (48.9% in the replayed forward days; 50.4% as published), and `kama` on WTI alone.
  `oilvol` and `fib` are lower lately (about 46-47%) but were also just under 50% in one half; all their ranges include 50%.
- `levels` scores best only because it always says up. In the second half it says up every single time, so its 50.7%
  IS the share of times oil went up first. It says nothing about when.
- The WTI-Brent curve card (`oilspread`) leans down on 100% of forward sessions (-4.3 points), but in history it was split about
  50 / 48% up. Centring would remove only about 0.3 points. Its lean comes from today's curve, not from a built-in fault.
- `regime` never leans up on oil now, and centring would remove 2 to 2.5 points of down lean in history (0.6 forward). It is
  silent too often (29 to 70% of sessions) to meet the registered line for a standing lean.
- Ten more cards had trust for only the first six hours of 11 Nov 2026 (an older voting list). Five were silent; `trend`,
  `strategies`, `momentum`, `meanrev` and `pullback` are in `tables.md`. None reaches the "misleads" line.

## Leaving one card out (description only; trust not learned again)

Change in the Lead's right rate, in points. First half / second half / forward:
- without `levels`: -1.86 (-3.44 to -0.39) / -0.71 (-2.57 to +1.05) / +2.10 (-9.86 to +13.17)
- without `regime`: +0.82 (+0.11 to +1.49) / -0.04 (-0.80 to +0.70) / 0.00
- without `mavg`: +0.59 (+0.15 to +1.07) / +0.04 (-0.22 to +0.31) / +0.37
- every other card: within 0.3 points in both halves.

`regime` and `mavg` look worth removing on the first half and do nothing on the second: not stable.

## Part 2: the centred Lead on energy

| | as it is | centred | difference | check |
|---|---|---|---|---|
| 1. right rate, first half (116,650 calls) | 51.2 | 49.3 | -1.87 (-3.34 to -0.44) | FAILS (worse, whole range below zero) |
| 1. right rate, second half (121,365 calls) | 50.6 | 50.3 | -0.27 (-1.82 to +1.21) | FAILS |
| 2. trail Setups book, first half | +31.2R (1,438) | +7.9R (1,446) | -23.3R | FAILS |
| 2. trail Setups book, second half | -85.5R (1,494) | -107.8R (1,468) | -22.3R | FAILS |
| beside: right rate, forward (3,285 calls) | 49.5 | 51.4 | +1.89 (-8.95 to +11.99) | decides nothing |
| beside: book, forward | +5.7R (43) | +5.7R (43) | 0 | decides nothing |

**Verdict: "not shown to help".** As the registration expected. Cost 0.04% a side. With switch calls left in: -1.60 and -0.53 points.
On the move 96 bars later: -3.50 and -3.13 points, both ranges below zero. Without setups that meet a switch the book also gets worse
in both halves (+12.1R to -5.7R; -73.1R to -85.3R).

The forward book is the same on both Leads because the Lead decided none of it: all 43 setups were "forced" entries (the Lead
never reached its 5-point bar, so the side came from the higher-timeframe trend). In the second half that was already 1,272 of
1,494. So for oil the book mostly measures the forced rule, not the cards.

## The 46%

- The page says 45.7% of 5,670. The same sum here: 46.0% of 5,670 (7 days: 38.4%, page 37.9%).
- The page's "30 days" counts 2,880 stored sessions. Oil trades fewer hours than crypto, so for oil that reaches back to 23 Oct 2026.
  2,080 of those 5,670 calls are from before the engine's first oil call (11 Nov): 40.6% right. Since then: 49.1%.
- AS PUBLISHED at the time: 49.1% of 3,543 (41.8-56.9), or 50.2% with switch calls out. The last week was poor either way (37.9%).
- As published the Lead leaned up on 89% of steps. Up calls 50.1%, down calls 51.3%: neither side is the fault.
- By half, as published: 59.2% to 25 Nov, 44.7% from 26 Nov. Weeks run from 40% to 64%.

This window part was looked at after the first run. It explains the page's number and judges nothing.

## Deviations and choices the registration left open

1. The cut between the two halves of the forward days (26 Nov) was not in the registration. I fixed it in the script before any result.
2. The reading lines are read on WTI and Brent pooled, with each market beside. "90% of sessions" counts silent sessions too.
   Shares and mean leans use all sessions; only right rates leave switch calls out.
3. The published card odds are stored to three decimals, so a lean under 0.1 point counts as silent.
4. The published oil record starts 11 Nov 05:45, not 10 Nov (no oil calls before). The first possible history call is 27 Feb 2020.
5. Added after the first run, described only: the page's window (above) and the count of forced entries.

## Shaky

- The forward days are 23 trading days of one market spell. Calls overlap, so their day ranges are if anything too narrow.
- Contract switches before Nov 2026 are forecast by a rule fitted to one seen cycle; about 16% of calls were left out on it.
- Forward replay is not the live record: published and replayed Lead agree on the side in 96% of steps (correlation 0.95).
- Fifteen cards that spoke were looked at on two markets and three spans. A few odd figures are expected by luck (`mavg` 58% lately, for example).
- This history has been looked at many times. Nothing here is a proven edge, for or against a card.
