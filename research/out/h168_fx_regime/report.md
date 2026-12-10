# H168: the FX regime card on history (is the label correct, does the score mean anything?)

Engine think15-v5.2.21. Calls on daily bars 2020-01-01 to 2026-11-11 (each graded on its next 20 daily bars), six pairs pooled: 12861 calls.
Rule and constants: research/HYPOTHESES.md H168, engine15/fx_regime.py. Nothing was tuned.

**Result: does NOT pass.**

| | Calls | Card correct % | Persistence % | Base rate % (class) |
|---|---|---|---|---|
| All | 12861 | 64.99 | 59.19 | 76.22 (range) |
| First half (before 2023-06-07) | 6437 | 65.70 | 60.28 | 76.84 (range) |
| Second half | 6424 | 64.29 | 58.09 | 75.61 (range) |
| EURUSD | 2144 | 63.67 | 57.37 | 75.89 (range) |
| GBPUSD | 2143 | 66.96 | 60.85 | 77.41 (range) |
| AUDUSD | 2144 | 64.83 | 58.91 | 76.03 (range) |
| USDCAD | 2144 | 62.73 | 56.53 | 73.60 (range) |
| USDCHF | 2144 | 66.88 | 61.71 | 78.78 (range) |
| NZDUSD | 2142 | 64.89 | 59.76 | 75.63 (range) |

Block bootstrap (108 blocks of 20 daily bars, 2000 draws, seed 7), 95% intervals in points:
- card minus persistence: +4.47 to +7.28
- card minus base rate: -13.51 to -9.12

Legs:
- 1_low_end_of_card_minus_persistence_above_0: yes
- 2_low_end_of_card_minus_base_rate_above_0: no
- 3_above_both_baselines_in_each_half: no

## The score

Calls scored 50 or more: 8245, correct 58.33%. Below 50: 4616, correct 76.91%. Difference, 95% interval: -23.10 to -14.21 points. **Score informative: no.**

| Score | Calls | Correct % |
|---|---|---|
| 0-24 | 2565 | 79.26 |
| 25-49 | 2051 | 73.96 |
| 50-74 | 4409 | 52.35 |
| 75-100 | 3836 | 65.2 |

## What each label was followed by

| Label | Calls | Correct % | then up | then down | then range |
|---|---|---|---|---|---|
| up | 960 | 7.81 | 75 | 148 | 737 |
| down | 1087 | 7.36 | 145 | 80 | 862 |
| range | 10814 | 75.86 | 1244 | 1366 | 8204 |

Labels given: up 7.5%, down 8.4%, range 84.1%. Realised: up 11.4%, down 12.4%, range 76.2%.

## The vol label (descriptive, no pass bar)

12861 calls, correct 46.97%; realised high on 45.10% of them. descriptive: the call is today's reading said again; no pass bar.

History can reject, never prove. A pass would not be a proven edge; a fail does not stop the card from being shown with its record. Nothing here changes a book, a vote or anything members see.
