# H169: the top forward books on the six FX majors in history (USDJPY's shadow-book settings)

Engine think15-v5.2.20 (H166 ran think15-v5.2.19). Window 2020-01-01 22:00:00+00:00 to 2026-12-10 05:45:00+00:00 (middle 2023-06-22 02:00:00+00:00). Not graded (data): none.

Check: H166's main book replayed again on this run's inputs gives H166's gain, worst fall and trades on every market. Window the same as H166's: yes.

Settings for every book and pair: cost 0.0001 a side, leverage cap 100.0, no fill delay, no early fill. Pass = gain above 0, both halves above 0, above 0 at 2.2x costs, beats 90% of 50 shifted-odds draws.

**Passing cells: 0 of 24.** No book passes on any pair.

## Gain % at a glance

| Market | main (H166) | b_trail | b_targets | b_ema20_1h_t1 | b_sma20_1h_t1 |
|---|---|---|---|---|---|
| EURUSD | -55.82 | -75.07 | -55.82 | -60.83 | -57.95 |
| GBPUSD | -67.44 | -87.97 | -67.44 | -80.71 | -77.96 |
| AUDUSD | -71.46 | -84.53 | -71.46 | -82.85 | -79.64 |
| USDCAD | -66.45 | -89.19 | -66.45 | -68.20 | -64.78 |
| USDCHF | -53.19 | -81.23 | -53.19 | -66.99 | -67.42 |
| NZDUSD | -77.47 | -91.00 | -77.47 | -87.99 | -84.75 |
| USDJPY (reference) | -4.23 | -61.36 | -4.23 | -35.24 | +1.49 |

## b_trail: B: trailing swing / 2 ATR stop after 1R

Rule `{"trail": true}`.

| Market | Book | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats shifted | Hold % | Passes |
|---|---|---|---|---|---|---|---|---|---|---|
| EURUSD | b_trail | -75.07 | -88.12 | 1621 | -23.06 | -67.60 | -97.09 | 100% | -2.97 | no |
| EURUSD | main (H166) | -55.82 | -77.29 | 811 | +7.57 | -58.93 | -84.46 | 56% | -2.97 | no |
| GBPUSD | b_trail | -87.97 | -90.13 | 1616 | -53.12 | -74.33 | -98.15 | 90% | -1.60 | no |
| GBPUSD | main (H166) | -67.44 | -71.74 | 793 | -15.13 | -61.64 | -86.88 | 96% | -1.60 | no |
| AUDUSD | b_trail | -84.53 | -91.29 | 1671 | -60.51 | -60.83 | -96.50 | 48% | -5.99 | no |
| AUDUSD | main (H166) | -71.46 | -85.10 | 861 | -42.64 | -50.24 | -86.53 | 18% | -5.99 | no |
| USDCAD | b_trail | -89.19 | -92.33 | 1570 | -67.97 | -66.26 | -98.89 | 72% | +10.12 | no |
| USDCAD | main (H166) | -66.45 | -78.79 | 818 | -42.07 | -42.09 | -89.85 | 34% | +10.12 | no |
| USDCHF | b_trail | -81.23 | -86.77 | 1549 | -75.07 | -24.72 | -96.97 | 78% | -11.81 | no |
| USDCHF | main (H166) | -53.19 | -68.97 | 772 | -35.56 | -27.36 | -80.66 | 90% | -11.81 | no |
| NZDUSD | b_trail | -91.00 | -94.25 | 1640 | -67.93 | -71.92 | -97.83 | 74% | -19.25 | no |
| NZDUSD | main (H166) | -77.47 | -85.85 | 843 | -35.30 | -65.18 | -88.91 | 86% | -19.25 | no |
| USDJPY (reference) | b_trail | -61.36 | -69.93 | 1537 | -26.41 | -47.49 | -93.97 | 14% | +46.83 | - |
| USDJPY (reference) | main (H166) | -4.23 | -53.02 | 720 | -19.77 | +19.37 | -57.85 | 80% | +46.83 | - |

How its trades ended (all rows, six pairs): TRAIL 4726, STOP 4723, FLIP 218.

## b_targets: B: half at Target 1, rest at Target 2

Rule `{"targets": true, "early": true}`.

| Market | Book | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats shifted | Hold % | Passes |
|---|---|---|---|---|---|---|---|---|---|---|
| EURUSD | b_targets | -55.82 | -77.29 | 811 | +7.57 | -58.93 | -84.46 | 56% | -2.97 | no |
| EURUSD | main (H166) | -55.82 | -77.29 | 811 | +7.57 | -58.93 | -84.46 | 56% | -2.97 | no |
| GBPUSD | b_targets | -67.44 | -71.74 | 793 | -15.13 | -61.64 | -86.88 | 96% | -1.60 | no |
| GBPUSD | main (H166) | -67.44 | -71.74 | 793 | -15.13 | -61.64 | -86.88 | 96% | -1.60 | no |
| AUDUSD | b_targets | -71.46 | -85.10 | 861 | -42.64 | -50.24 | -86.53 | 18% | -5.99 | no |
| AUDUSD | main (H166) | -71.46 | -85.10 | 861 | -42.64 | -50.24 | -86.53 | 18% | -5.99 | no |
| USDCAD | b_targets | -66.45 | -78.79 | 818 | -42.07 | -42.09 | -89.85 | 34% | +10.12 | no |
| USDCAD | main (H166) | -66.45 | -78.79 | 818 | -42.07 | -42.09 | -89.85 | 34% | +10.12 | no |
| USDCHF | b_targets | -53.19 | -68.97 | 772 | -35.56 | -27.36 | -80.66 | 90% | -11.81 | no |
| USDCHF | main (H166) | -53.19 | -68.97 | 772 | -35.56 | -27.36 | -80.66 | 90% | -11.81 | no |
| NZDUSD | b_targets | -77.47 | -85.85 | 843 | -35.30 | -65.18 | -88.91 | 86% | -19.25 | no |
| NZDUSD | main (H166) | -77.47 | -85.85 | 843 | -35.30 | -65.18 | -88.91 | 86% | -19.25 | no |
| USDJPY (reference) | b_targets | -4.23 | -53.02 | 720 | -19.77 | +19.37 | -57.85 | 80% | +46.83 | - |
| USDJPY (reference) | main (H166) | -4.23 | -53.02 | 720 | -19.77 | +19.37 | -57.85 | 80% | +46.83 | - |

How its trades ended (all rows, six pairs): STOP 2811, T1+T2 1189, T1+STOP_BE 685, FLIP 200, T1+FLIP 13.

## b_ema20_1h_t1: EMA trail: EMA20 on 1h after Target 1 (history: -$26k vs hold +$329k)

Rule `{"ma_trail": "1h ema20", "ma_arm": "t1"}`.

| Market | Book | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats shifted | Hold % | Passes |
|---|---|---|---|---|---|---|---|---|---|---|
| EURUSD | b_ema20_1h_t1 | -60.83 | -82.90 | 884 | +46.74 | -73.31 | -88.15 | 86% | -2.97 | no |
| EURUSD | main (H166) | -55.82 | -77.29 | 811 | +7.57 | -58.93 | -84.46 | 56% | -2.97 | no |
| GBPUSD | b_ema20_1h_t1 | -80.71 | -84.35 | 921 | -43.91 | -65.61 | -93.45 | 88% | -1.60 | no |
| GBPUSD | main (H166) | -67.44 | -71.74 | 793 | -15.13 | -61.64 | -86.88 | 96% | -1.60 | no |
| AUDUSD | b_ema20_1h_t1 | -82.85 | -89.88 | 950 | -50.39 | -65.43 | -92.70 | 38% | -5.99 | no |
| AUDUSD | main (H166) | -71.46 | -85.10 | 861 | -42.64 | -50.24 | -86.53 | 18% | -5.99 | no |
| USDCAD | b_ema20_1h_t1 | -68.20 | -81.47 | 920 | -51.44 | -34.51 | -91.87 | 86% | +10.12 | no |
| USDCAD | main (H166) | -66.45 | -78.79 | 818 | -42.07 | -42.09 | -89.85 | 34% | +10.12 | no |
| USDCHF | b_ema20_1h_t1 | -66.99 | -77.28 | 888 | -61.20 | -14.92 | -88.43 | 74% | -11.81 | no |
| USDCHF | main (H166) | -53.19 | -68.97 | 772 | -35.56 | -27.36 | -80.66 | 90% | -11.81 | no |
| NZDUSD | b_ema20_1h_t1 | -87.99 | -92.74 | 968 | -51.79 | -75.10 | -94.77 | 88% | -19.25 | no |
| NZDUSD | main (H166) | -77.47 | -85.85 | 843 | -35.30 | -65.18 | -88.91 | 86% | -19.25 | no |
| USDJPY (reference) | b_ema20_1h_t1 | -35.24 | -64.31 | 877 | -10.67 | -27.50 | -77.13 | 44% | +46.83 | - |
| USDJPY (reference) | main (H166) | -4.23 | -53.02 | 720 | -19.77 | +19.37 | -57.85 | 80% | +46.83 | - |

How its trades ended (all rows, six pairs): STOP 3208, TRAIL_MA 2121, FLIP 202.

## b_sma20_1h_t1: SMA trail: SMA20 on 1h after Target 1 (history: -$25k vs hold +$329k)

Rule `{"ma_trail": "1h sma20", "ma_arm": "t1"}`.

| Market | Book | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats shifted | Hold % | Passes |
|---|---|---|---|---|---|---|---|---|---|---|
| EURUSD | b_sma20_1h_t1 | -57.95 | -83.46 | 895 | +54.22 | -72.73 | -87.67 | 88% | -2.97 | no |
| EURUSD | main (H166) | -55.82 | -77.29 | 811 | +7.57 | -58.93 | -84.46 | 56% | -2.97 | no |
| GBPUSD | b_sma20_1h_t1 | -77.96 | -82.22 | 944 | -38.28 | -64.29 | -92.77 | 94% | -1.60 | no |
| GBPUSD | main (H166) | -67.44 | -71.74 | 793 | -15.13 | -61.64 | -86.88 | 96% | -1.60 | no |
| AUDUSD | b_sma20_1h_t1 | -79.64 | -88.68 | 967 | -40.39 | -65.83 | -91.44 | 48% | -5.99 | no |
| AUDUSD | main (H166) | -71.46 | -85.10 | 861 | -42.64 | -50.24 | -86.53 | 18% | -5.99 | no |
| USDCAD | b_sma20_1h_t1 | -64.78 | -80.38 | 925 | -37.73 | -43.44 | -91.16 | 86% | +10.12 | no |
| USDCAD | main (H166) | -66.45 | -78.79 | 818 | -42.07 | -42.09 | -89.85 | 34% | +10.12 | no |
| USDCHF | b_sma20_1h_t1 | -67.42 | -77.09 | 915 | -59.25 | -20.04 | -89.03 | 90% | -11.81 | no |
| USDCHF | main (H166) | -53.19 | -68.97 | 772 | -35.56 | -27.36 | -80.66 | 90% | -11.81 | no |
| NZDUSD | b_sma20_1h_t1 | -84.75 | -90.48 | 965 | -42.32 | -73.57 | -93.35 | 88% | -19.25 | no |
| NZDUSD | main (H166) | -77.47 | -85.85 | 843 | -35.30 | -65.18 | -88.91 | 86% | -19.25 | no |
| USDJPY (reference) | b_sma20_1h_t1 | +1.49 | -65.09 | 872 | +32.12 | -23.18 | -63.79 | 82% | +46.83 | - |
| USDJPY (reference) | main (H166) | -4.23 | -53.02 | 720 | -19.77 | +19.37 | -57.85 | 80% | +46.83 | - |

How its trades ended (all rows, six pairs): STOP 3230, TRAIL_MA 2179, FLIP 202.

History can reject, never prove. Nothing here reaches the page, the signals, the vault or any member.
