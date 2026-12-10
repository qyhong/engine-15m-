# H170: PENDULUM on the six FX majors, always-on and range-only (history)

The AI Trading bot's PENDULUM rule (trio_book.py), copied as written; Mind 15's daily `regime` for the gate. Window 2020-01-01 to 2026-12-10. $10,000 per pair; the bot's sizing (20% of equity at risk, notional capped at 3x); cost 0.0001 a side. Registered in research/HYPOTHESES.md (H170) before any number. 12 graded readings (2 variants x 6 pairs).

## A. Always-on (graded)

| Pair | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats placebo | Hold % | Passes |
|---|---|---|---|---|---|---|---|---|---|
| EURUSD | +1.88 | -25.58 | 407 | +25.20 | -18.63 | -24.01 | 76% | -2.92 | no |
| GBPUSD | -0.04 | -22.81 | 393 | +9.31 | -8.56 | -24.69 | 74% | -1.67 | no |
| AUDUSD | -42.73 | -49.61 | 402 | -42.24 | -0.84 | -57.16 | 24% | -5.96 | no |
| USDCAD | -53.21 | -54.41 | 404 | -46.92 | -11.86 | -65.04 | 0% | +10.11 | no |
| USDCHF | -26.61 | -45.58 | 401 | -15.63 | -13.02 | -45.07 | 44% | -11.85 | no |
| NZDUSD | -26.06 | -43.07 | 391 | -13.27 | -14.75 | -44.25 | 60% | -19.42 | no |
| USDJPY (reference) | -30.96 | -36.74 | 395 | -18.32 | -15.48 | -48.08 | 42% | +46.96 | - |

## B. Range-only (graded)

| Pair | Gain % | Worst fall % | Trades | 1st half % | 2nd half % | At 2.2x costs % | Beats placebo | Hold % | Passes |
|---|---|---|---|---|---|---|---|---|---|
| EURUSD | -0.32 | -26.79 | 356 | +21.76 | -18.13 | -22.86 | 72% | -2.92 | no |
| GBPUSD | +4.08 | -25.29 | 353 | +11.59 | -6.73 | -19.29 | 80% | -1.67 | no |
| AUDUSD | -15.06 | -40.61 | 353 | -21.02 | +7.54 | -34.14 | 70% | -5.96 | no |
| USDCAD | -35.00 | -37.16 | 353 | -30.77 | -6.11 | -49.61 | 16% | +10.11 | no |
| USDCHF | -27.97 | -41.57 | 355 | -22.02 | -7.63 | -44.24 | 32% | -11.85 | no |
| NZDUSD | -31.11 | -39.70 | 345 | -19.60 | -14.32 | -46.29 | 42% | -19.42 | no |
| USDJPY (reference) | -38.39 | -42.88 | 339 | -35.73 | -4.13 | -51.76 | 22% | +46.96 | - |

## Time in each regime (share of 15m rows in the window, last closed daily bar)

| Pair | Range % (RANGE + TRANSITION) | Trend % (TREND_* + MOMENTUM_*) | RANGE label only % | TRANSITION % | TREND_UP % | TREND_DOWN % | MOMENTUM_* % |
|---|---|---|---|---|---|---|---|
| EURUSD | 83.7 | 16.3 | 45.3 | 38.4 | 8.2 | 8.2 | 0.0 |
| GBPUSD | 84.6 | 15.4 | 46.8 | 37.8 | 8.5 | 6.9 | 0.0 |
| AUDUSD | 83.0 | 17.0 | 49.0 | 34.1 | 7.8 | 9.2 | 0.0 |
| USDCAD | 82.6 | 17.4 | 48.6 | 34.0 | 10.1 | 7.3 | 0.0 |
| USDCHF | 85.1 | 14.9 | 47.8 | 37.3 | 5.6 | 9.3 | 0.0 |
| NZDUSD | 82.7 | 17.4 | 46.8 | 35.8 | 5.3 | 12.1 | 0.0 |
| USDJPY (reference) | 80.8 | 19.2 | 47.2 | 33.6 | 16.8 | 2.4 | 0.0 |

## Primary question: does range-only beat always-on?

**Range-only did not beat always-on.** B's gain is higher on 3 of 6 pairs; B's average result per trade is higher on 3 of 6.

| Pair | A gain % | B gain % | A avg % per trade | B avg % per trade | A's trades B changes % |
|---|---|---|---|---|---|
| EURUSD | +1.88 | -0.32 | +0.0161 | +0.0105 | 27.0 |
| GBPUSD | -0.04 | +4.08 | +0.0152 | +0.0263 | 24.4 |
| AUDUSD | -42.73 | -15.06 | -0.1126 | -0.0230 | 25.6 |
| USDCAD | -53.21 | -35.00 | -0.1784 | -0.1130 | 21.5 |
| USDCHF | -26.61 | -27.97 | -0.0653 | -0.0798 | 19.4 |
| NZDUSD | -26.06 | -31.11 | -0.0512 | -0.0836 | 24.0 |

## A's trades by the regime at entry (reported only)

| Pair | Range: trades | Range: avg R | Range: win % | Trend: trades | Trend: avg R | Trend: win % |
|---|---|---|---|---|---|---|
| EURUSD | 340 | -0.003 | 47.9 | 67 | -0.025 | 44.8 |
| GBPUSD | 332 | +0.016 | 48.2 | 61 | -0.107 | 44.3 |
| AUDUSD | 331 | -0.010 | 48.0 | 71 | -0.177 | 42.3 |
| USDCAD | 332 | -0.100 | 44.9 | 72 | -0.169 | 45.8 |
| USDCHF | 339 | -0.038 | 48.7 | 62 | -0.089 | 46.8 |
| NZDUSD | 325 | -0.013 | 48.9 | 66 | -0.138 | 45.5 |
| USDJPY (reference) | 317 | -0.053 | 47.6 | 78 | -0.064 | 47.4 |

## The bot's exact books (reported only, not graded)

PENDULUM-strict: gate on the label RANGE exactly, exit after 2 daily bars not RANGE (the bot's PENDULUM). BASELINE-strict: no gate, the same exit (the bot's control).

| Pair | PENDULUM-strict gain % | worst fall % | trades | at 2.2x % | BASELINE-strict gain % | worst fall % | trades | at 2.2x % |
|---|---|---|---|---|---|---|---|---|
| EURUSD | -23.00 | -26.70 | 229 | -34.73 | -17.17 | -25.36 | 434 | -39.45 |
| GBPUSD | -7.65 | -19.96 | 227 | -21.59 | -30.75 | -42.85 | 430 | -49.21 |
| AUDUSD | +5.71 | -22.56 | 251 | -11.78 | -50.52 | -52.83 | 434 | -63.84 |
| USDCAD | -19.92 | -27.95 | 237 | -32.50 | -23.56 | -34.54 | 441 | -44.38 |
| USDCHF | -5.84 | -28.48 | 243 | -20.96 | -30.89 | -41.58 | 440 | -49.67 |
| NZDUSD | +0.98 | -18.25 | 225 | -14.13 | -17.22 | -34.30 | 433 | -39.43 |
| USDJPY (reference) | +2.05 | -22.01 | 224 | -13.16 | -22.49 | -32.13 | 435 | -43.36 |

## Trades, sizing and exits (variant A; reported only)

| Pair | Win % | Avg R | Avg % per trade | Avg leverage | Capped at 3x % | Exits |
|---|---|---|---|---|---|---|
| EURUSD | 47.4 | -0.006 | +0.0161 | 3.00 | 100.0 | STOP 198, TIME_STOP 80, TPFINAL 129 |
| GBPUSD | 47.6 | -0.003 | +0.0152 | 3.00 | 100.0 | STOP 187, TIME_STOP 89, TPFINAL 117 |
| AUDUSD | 47.0 | -0.040 | -0.1126 | 3.00 | 100.0 | STOP 196, TIME_STOP 94, TPFINAL 112 |
| USDCAD | 45.0 | -0.112 | -0.1784 | 3.00 | 100.0 | STOP 201, TIME_STOP 98, TPFINAL 105 |
| USDCHF | 48.4 | -0.046 | -0.0653 | 3.00 | 100.0 | STOP 189, TIME_STOP 102, TPFINAL 110 |
| NZDUSD | 48.3 | -0.034 | -0.0512 | 3.00 | 100.0 | STOP 181, TIME_STOP 100, TPFINAL 110 |
| USDJPY (reference) | 47.6 | -0.055 | -0.0763 | 3.00 | 100.0 | STOP 189, TIME_STOP 93, TPFINAL 113 |

## How faithful the port is

- The four rule functions (`stoch_k`, `atr`, `pendulum_signal`, `levels`) are copied from trio_book.py. Lifted from the bot's file by name and run on EURUSD's 4H bars: 493 bars compared (130 with a signal), 0 signal mismatches, 0 ATR mismatches, 0 level mismatches. Constants equal: True.
- Mind 15's `regime_daily` against the bot's own classifier (`regime.py::_label_at`) on 273 daily bars: 2 label mismatches.
- The hourly join against `data.htf_on_15`: 0 mismatches in 49490 rows.
- The bot's own PENDULUM trades: none found locally (eth-signal-bot/research/local/r5_trio_pendulum holds the audit's scripts and notes; the bot's fills live on its box, which this study does not read). So no trade-by-trade comparison with the bot's record was possible.
- Different from the bot by necessity: FX bars instead of Binance's (4H and daily bars cut on UTC from 15m bars, so a week's first and last bars are short and Sunday is a short daily bar, as in the engine); one pair per $10,000 book (no three-open limit); cost 0.0001 instead of 0.0010; the regime read from Mind 15's code; stops and targets are filled at their level, as the bot's paper book does (no gap slippage).

History can reject, never prove. Nothing here reaches a book, the page, the signals, the vault or any member.
