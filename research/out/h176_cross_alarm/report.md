# H176: the cross-market rally alarm (history; registered 12 Dec 2026)

**Check first, on H171's span: the books without the rule are H171's (gain, worst fall, trades; group; alarms): yes.** Group -30.21%, largest fall -57.31% (H171 -30.21%, -57.31%); 386 alarms (H171 386).

**Result: it does NOT pass (4 of 6 cells). By the registered rule the idea is dropped and nothing is built.**

**In plain words.** Halving the other markets' shorts after an alarm was better than leaving them alone, in both halves. But
halving the same number of shorts at random times was better than leaving them alone too, in at least 99.5% of the draws,
and it usually helped MORE than waiting for an alarm: the rule beat only 22% of the random draws in the first half and 3%
in the second, where 95% was needed. So the gain comes from holding smaller bets in books that lose, not from the alarm.

**The ten worst months.** The rule made seven of them smaller, one was unchanged and two were slightly deeper. Only one
changed much (March to April 2020, -14.7% to -7.7%); the other nine moved by 2 points or less.

**Twins left out (variant A).** 448 halvings instead of 503, and weaker: it beat 4% of its own random draws in each half.

## The pass conditions (primary: halve, twins count as "other")

Verdict window 2020-02-05 to 2026-11-09, cut at 2023-06-26. The S&P book starts in Jan 2021.

| Half | Group as it is | With the rule | 1. Not worse | Largest fall as it is / with | 2. Shallower | Random draws: 5% / median / 95% | Rule better than | 3. At least 95% | All |
|---|---|---|---|---|---|---|---|---|---|
| first | -7.57% | -1.42% | yes | -40.92% / -38.22% | yes | -4.25 / +1.16 / +6.92% | 22.1% of them | NO | NO |
| second | -29.11% | -25.38% | yes | -35.23% / -31.16% | yes | -24.85 / -21.36 / -17.87% | 3.2% of them | NO | NO |

## Beside it

| | Halvings | First half: change / fall | beats draws on change / on fall | Second half: change / fall | beats draws on change / on fall | Whole window: change / fall | beats draws |
|---|---|---|---|---|---|---|---|
| As they are | 0 | -7.57 / -40.92% | | -29.11 / -35.23% | | -34.48 / -57.31% | |
| The rule (halve, twins in) | 503 | -1.42 / -38.22% | 22.1% / 32.0% | -25.38 / -31.16% | 3.2% / 15.2% | -26.45 / -52.71% | 4.0% / 5.4% |
| A: twins left out | 448 | -5.11 / -39.23% | 4.3% / 16.8% | -25.68 / -31.30% | 4.0% / 22.3% | -29.48 / -53.67% | 1.0% / 3.1% |
| B: close instead of halve | 912 closings | +4.02 / -33.01% | no draws | -30.72 / -36.45% | no draws | -27.94 / -52.95% | no draws |

Rule: halving at random was better than leaving the books alone in 99.5% of the draws in the first half and 100.0% in the second. 0 halvings found no place in 5000 draws. The fast arithmetic equals the engine's own resumed book to 4.6e-14.

A: halving at random was better than leaving the books alone in 99.4% of the draws in the first half and 100.0% in the second. 0 halvings found no place in 5000 draws. The fast arithmetic equals the engine's own resumed book to 5.4e-14.

B per book (closings, change of the book's equity at the end of the window against no rule): BTC 175, +84.9%, ETH 157, +35.0%, gold 82, +11.9%, silver 111, +36.2%, JPY 83, -33.5%, S&P 67, +16.4%, WTI 118, -4.4%, Brent 119, -28.4%.

## How often it acted

386 alarms rang in the window; 227 of them halved something: 503 halvings in 136 calendar weeks, 63 of them on the alarm's twin.

| Market | Halvings on other books its alarms caused | Its own shorts halved | of its short trades | Helped | Median / mean, % of the book | Sum |
|---|---|---|---|---|---|---|
| BTC | 21 | 115 | 805 | 64% | +0.52 / +0.17 | +19.37 |
| ETH | 66 | 96 | 916 | 56% | +0.40 / -0.26 | -25.32 |
| gold | 125 | 43 | 290 | 56% | +0.18 / +0.03 | +1.35 |
| silver | 99 | 53 | 281 | 76% | +0.64 / +0.56 | +29.61 |
| JPY | 106 | 43 | 280 | 65% | +0.53 / +0.34 | +14.49 |
| S&P | 24 | 33 | 68 | 64% | +0.66 / +0.46 | +15.32 |
| WTI | 20 | 66 | 324 | 61% | +0.56 / +0.13 | +8.29 |
| Brent | 42 | 54 | 320 | 67% | +0.62 / +0.32 | +17.15 |

| Set | Halvings | Helped the trade | Median | Mean | Sum |
|---|---|---|---|---|---|
| all | 503 | 63% | +0.51 | +0.16 | +80.25 |
| first half | 225 | 62% | +0.52 | +0.19 | +42.22 |
| second half | 278 | 64% | +0.50 | +0.14 | +38.03 |
| the alarm's twin | 63 | 79% | +0.83 | +0.58 | +36.44 |
| not the twin | 440 | 61% | +0.46 | +0.10 | +43.82 |
| 2020 | 65 | 65% | +0.57 | +0.22 | +14.41 |
| 2021 | 35 | 66% | +1.06 | +0.02 | +0.74 |
| 2022 | 105 | 58% | +0.52 | +0.24 | +25.58 |
| 2023a | 20 | 65% | +0.48 | +0.07 | +1.50 |
| 2023b | 16 | 56% | +0.36 | +0.01 | +0.15 |
| 2024 | 48 | 73% | +0.74 | +0.38 | +18.26 |
| 2025 | 92 | 52% | +0.09 | -0.22 | -20.53 |
| 2026 | 122 | 70% | +0.58 | +0.33 | +40.15 |

The effect is the change of the final result of that one trade, in % of the book, costs included.

## Few weeks carry it

| Part | Acted weeks | Weeks that helped | Group's log gain, % | 90% range from resampling the weeks |
|---|---|---|---|---|
| first half | 66 | 44 | +6.46 | -0.34 to +13.31 |
| second half | 70 | 41 | +5.13 | -2.74 to +13.26 |
| both | 136 | 85 | +11.59 | +1.17 to +21.91 |

Best weeks (Monday, halvings, log gain %): 2022-02-21, 7, +1.93; 2024-08-05, 11, +1.89; 2025-04-07, 17, +1.79; 2026-02-02, 10, +1.11; 2020-03-30, 4, +1.00. Worst: 2026-01-26, 10, -1.03; 2022-11-07, 7, -1.04; 2021-05-17, 5, -1.04; 2025-10-13, 5, -1.41; 2025-03-31, 6, -1.63.

## H171's ten worst 30-day falls, without and with the rule

| From | To | As it was | With the rule |
|---|---|---|---|
| 2020-09-09 | 2020-10-09 | -15.66% | -15.29% |
| 2020-03-18 | 2020-04-17 | -14.73% | -7.69% |
| 2022-03-08 | 2022-04-07 | -13.96% | -13.12% |
| 2026-07-20 | 2026-08-19 | -12.89% | -10.94% |
| 2021-01-08 | 2021-02-07 | -12.33% | -11.23% |
| 2021-05-10 | 2021-06-09 | -12.15% | -12.93% |
| 2022-09-23 | 2022-10-23 | -11.24% | -9.55% |
| 2026-04-30 | 2026-05-30 | -10.93% | -9.97% |
| 2021-03-09 | 2021-04-08 | -10.54% | -10.54% |
| 2023-02-02 | 2023-03-04 | -10.07% | -10.52% |

History only. It can reject, never prove; nothing here reaches the page, the signals, the vault or any member, and nothing here is a proven edge.
