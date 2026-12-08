# H150. Weather score of the centred Lead on BTC and ETH (on history)

**Verdict: "not luck on history".** On history only; nothing here is a proven edge. History was looked at many times and the last year was already read by H133.

Strong calls (|Lead| >= 5 points), 24-hour grade, both coins pooled, to 2026-11-30 23:45. Halves split at 2023-06-08.

## The five points

1. PASS. Up and down calls against the usual share, both halves.
   - h1: up calls right 55.11% (10476) against usual up 50.21%; down calls right 53.14% (16300) against usual down 49.79%: PASS
   - h2: up calls right 57.58% (9699) against usual up 50.12%; down calls right 54.21% (9686) against usual down 49.88%: PASS
2. PASS. The Lead against the better parrot on the same rows, both halves.
   - h1: Lead 53.91% (26776); always down 49.91%; follow 30 days 52.77%: PASS
   - h2: Lead 55.90% (19385); always down 48.31%; follow 30 days 52.32%: PASS
3. PASS. Where the Lead disagrees with the 30-day parrot, both halves.
   - h1: Lead right 51.88% of 8064 disagreeing rows: PASS
   - h2: Lead right 56.31% of 5491 disagreeing rows: PASS
4. PASS. Against the Lead shifted to the wrong dates (10000 draws; needs p <= 0.01 overall, <= 0.10 each half).
   - all: real 54.75%; shifted mean 49.92%, 95th percentile 51.98%, best 54.55%; p = 0.0001
   - h1: real 53.91%; shifted mean 49.92%, 95th percentile 53.03%, best 56.54%; p = 0.0189
   - h2: real 55.90%; shifted mean 49.95%, 95th percentile 52.74%, best 55.69%; p = 0.0001
5. PASS. Points 1 and 2 on rising years pooled and on falling years pooled.
   - rising years: up calls 55.87% (13880) against usual up 50.88%; down calls 52.91% (15917) against usual down 49.12%: point 1 PASS. Lead 54.29%; always down 48.82%; follow 30 days 52.92%: point 2 PASS
   - falling years: up calls 57.24% (6295) against usual up 49.19%; down calls 54.54% (10069) against usual down 50.81%: point 1 PASS. Lead 55.58%; always down 50.01%; follow 30 days 51.97%: point 2 PASS

## Every cell

| cell | strong calls | up calls right | usual up | down calls right | usual down | Lead | always down | follow 30d | disagree rows | Lead right there |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| all | 46161 | 56.30% (20175) | 50.16% | 53.54% (25986) | 49.84% | 54.75% | 49.24% | 52.59% | 13555 | 53.68% |
| h1 | 26776 | 55.11% (10476) | 50.21% | 53.14% (16300) | 49.79% | 53.91% | 49.91% | 52.77% | 8064 | 51.88% |
| h2 | 19385 | 57.58% (9699) | 50.12% | 54.21% (9686) | 49.88% | 55.90% | 48.31% | 52.32% | 5491 | 56.31% |
| holdout | 4638 | 53.64% (1592) | 49.18% | 50.98% (3046) | 50.82% | 51.90% | 49.40% | 49.91% | 1044 | 54.41% |
| rising years | 29797 | 55.87% (13880) | 50.88% | 52.91% (15917) | 49.12% | 54.29% | 48.82% | 52.92% | 9553 | 52.13% |
| falling years | 16364 | 57.24% (6295) | 49.19% | 54.54% (10069) | 50.81% | 55.58% | 50.01% | 51.97% | 4002 | 57.37% |
| 2020 | 6783 | 50.87% (2522) | 52.58% | 48.02% (4261) | 47.42% | 49.08% | 48.43% | 52.17% | 2556 | 45.89% |
| 2021 | 8424 | 53.94% (2564) | 49.24% | 54.45% (5860) | 50.76% | 54.30% | 51.90% | 54.02% | 2917 | 50.39% |
| 2022 | 8085 | 57.15% (2859) | 48.46% | 56.33% (5226) | 51.54% | 56.62% | 51.56% | 52.60% | 1991 | 58.16% |
| 2023 | 6155 | 56.44% (4086) | 51.35% | 50.51% (2069) | 48.65% | 54.44% | 45.90% | 53.94% | 1189 | 51.30% |
| 2024 | 8435 | 59.11% (4708) | 50.57% | 57.39% (3727) | 49.43% | 58.35% | 48.18% | 51.68% | 2891 | 59.74% |
| 2025 | 4318 | 58.95% (1988) | 50.00% | 53.35% (2330) | 50.00% | 55.93% | 47.68% | 52.71% | 1115 | 56.23% |
| 2026 | 3961 | 55.04% (1448) | 49.12% | 51.93% (2513) | 50.88% | 53.07% | 49.38% | 49.89% | 896 | 57.03% |
| BTCUSDT all | 23067 | 56.23% (10547) | 50.23% | 54.48% (12520) | 49.77% | 55.28% | 49.58% | 52.59% | 6162 | 55.03% |
| BTCUSDT h1 | 13043 | 56.23% (5380) | 49.82% | 54.73% (7663) | 50.18% | 55.35% | 50.21% | 52.58% | 3517 | 55.13% |
| BTCUSDT h2 | 10024 | 56.24% (5167) | 50.63% | 54.09% (4857) | 49.37% | 55.20% | 48.76% | 52.61% | 2645 | 54.90% |
| ETHUSDT all | 23094 | 56.37% (9628) | 50.09% | 52.67% (13466) | 49.91% | 54.21% | 48.90% | 52.58% | 7393 | 52.55% |
| ETHUSDT h1 | 13733 | 53.92% (5096) | 50.59% | 51.73% (8637) | 49.41% | 52.54% | 49.63% | 52.96% | 4547 | 49.37% |
| ETHUSDT h2 | 9361 | 59.11% (4532) | 49.61% | 54.34% (4829) | 50.39% | 56.65% | 47.83% | 52.01% | 2846 | 57.62% |

Holdout, single years and single coins are description only.

## Rising and falling years

- BTCUSDT: 2019 rising (*), 2020 rising, 2021 rising, 2022 falling, 2023 rising, 2024 rising, 2025 falling, 2026 falling
- ETHUSDT: 2019 falling (*), 2020 rising, 2021 rising, 2022 falling, 2023 rising, 2024 rising, 2025 falling, 2026 falling
- (*) no stored bar of the year before: that year is read against its own first stored close.

## Check

H133's pooled strong-call hit rates recomputed here: all 54.75% (46161), h1 53.91% (26776), h2 55.90% (19385), holdout 51.90% (4638). Reproduces H133: True.
