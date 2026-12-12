# P8 fair value gap (H13): post-mortem and early retirement, 12 Dec 2026

Owner, 12 Dec 2026, to ten tasks ("Retire a losing strategy: p8_fvg lost $2,720 over 158 paper trades"): "B" (all ten). Paper only.

**It is retired early.** H13's own rule judges it at the later of 200 trades and 11 Dec 2026; it had 158. At 30 trades it read
"undecided", which by VERDICT_RULES.md meant run on to the finish. The owner's word ends it 42 trades before that line, as the owner
did with P1 and P10. To pass H13 (above +0.05R a trade, profit factor above 1.1, 4 of 6 markets up) those 42 would have had to
average about +0.88R each; the 158 averaged -0.17R.

| Live, 11 Nov to 12 Dec | Trades | Won | Average R | Net $ | Fees $ | Profit factor |
|---|---:|---:|---:|---:|---:|---:|
| All | 158 | 44% | -0.171 | -2,720 | 2,079 | 0.67 |
| BTC | 41 | 51% | -0.066 | -347 | 821 | 0.84 |
| ETH | 48 | 38% | -0.226 | -2,052 | 960 | 0.46 |
| Gold | 22 | 23% | -0.494 | -587 | 88 | 0.39 |
| Silver | 26 | 58% | +0.095 | +141 | 156 | 1.11 |
| USDJPY | 15 | 33% | -0.536 | -63 | 30 | 0.35 |
| S&P 500 | 6 | 83% | +0.501 | +189 | 24 | 4.30 |
| Longs | 67 | 42% | -0.198 | -1,301 | 858 | 0.68 |
| Shorts | 91 | 45% | -0.151 | -1,419 | 1,221 | 0.66 |

- Scoreboard verdict: "behind" (90% range of the mean: -$32.62 to -$1.81 a trade).
- Before costs it still lost about $641, so cheaper fills would not have saved it. H13 warned of this: "about zero before costs".
- Both sides lost, and both months lost: it was not the one-way market.
- Silver and the S&P 500 were up on 26 and 6 trades. That is hindsight on small counts, not a reason to keep them.

What happens: nothing is entered from the stamp in `playbook3.RETIRED` on; the record stays. One gold long from 11 Dec 15:00 UTC
(+5.8R at the last close) was open and runs to its own exit, so the final total will differ a little.
