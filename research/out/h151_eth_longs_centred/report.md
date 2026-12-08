# H151: a better helper for the members' longs (BTC and ETH both at 49R on the centred Lead?)

Registered 8 Dec 2026, 12:16 UTC, before any number (research/HYPOTHESES.md). History only, to 2026-11-30 23:45; long setups of the trail Setups book, each in its own R (costs in), joined when the opening Lead is at least the bar; "copy" is the members' paper copy (strictly above, FORCED skip). Not a proven edge. Nothing live changes.

**Verdict: "not shown".** The chosen candidate c2_eth_matched_bar fails: 1_whole_span_49R, 2_both_halves_at_or_above_old, 5_members_copy_not_below_old.

| rule | coin | bar | longs | R | first half | second half | holdout (n) | a year | won | worst fall | copy R (n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| OLD (old Lead) | BTC | 5 | 197 | +37.5 | +21.4 | +16.1 | -10.9 (20) | 29 | 60% | -12.7 | +37.5 (197) |
| OLD (old Lead) | ETH | 3 | 299 | +49.1 | +9.1 | +40.0 | +1.8 (32) | 44 | 58% | -13.4 | +48.5 (296) |
| TODAY (centred Lead) | BTC | 5 | 231 | +49.3 | +31.3 | +18.0 | -10.3 (21) | 34 | 62% | -13.0 | +49.3 (231) |
| TODAY (centred Lead) | ETH | 3 | 358 | +23.2 | -3.3 | +26.5 | +2.1 (42) | 52 | 54% | -21.5 | +23.5 (352) |
| 1. Walk-forward bar per coin (H135 F) [vault bar change] | BTC | 1 | 548 | +62.5 | +39.3 | +23.2 | -5.8 (70) | 80 | 55% | -17.2 | +56.6 (530) |
| 1. Walk-forward bar per coin (H135 F) [vault bar change] | ETH | 4 | 279 | +28.8 | +6.9 | +21.8 | +5.4 (27) | 41 | 56% | -13.7 | +28.2 (277) |
| 2. ETH bar matched to the old bar's pickiness [vault bar change] | BTC | 5 | 231 | +49.3 | +31.3 | +18.0 | -10.3 (21) | 34 | 62% | -13.0 | +49.3 (231) |
| 2. ETH bar matched to the old bar's pickiness [vault bar change] | ETH | 3.73 | 295 | +38.1 | +11.2 | +26.9 | +5.5 (30) | 43 | 58% | -11.3 | +37.5 (293) |
| 3. ETH long only when BTC's Lead agrees [vault rule change] | BTC | 5 | 231 | +49.3 | +31.3 | +18.0 | -10.3 (21) | 34 | 62% | -13.0 | +49.3 (231) |
| 3. ETH long only when BTC's Lead agrees [vault rule change] | ETH | 3 | 346 | +21.6 | -6.4 | +28.0 | +2.1 (42) | 51 | 54% | -23.0 | +21.9 (340) |
| 4. ETH long only when both Leads pass [ENGINE CHANGE (second Lead in the feed)] | BTC | 5 | 231 | +49.3 | +31.3 | +18.0 | -10.3 (21) | 34 | 62% | -13.0 | +49.3 (231) |
| 4. ETH long only when both Leads pass [ENGINE CHANGE (second Lead in the feed)] | ETH | 3 | 299 | +32.3 | +8.2 | +24.1 | +0.1 (35) | 44 | 56% | -13.4 | +34.5 (297) |
| 5. Centring per coin [ENGINE CHANGE (the Lead itself)] | BTC | 5 | 239 | +39.9 | +24.1 | +15.8 | -10.3 (21) | 35 | 59% | -13.0 | +39.9 (239) |
| 5. Centring per coin [ENGINE CHANGE (the Lead itself)] | ETH | 3 | 352 | +28.6 | +0.5 | +28.1 | +2.1 (42) | 52 | 55% | -19.5 | +27.9 (347) |
| 6. Trust per coin [ENGINE CHANGE (the Lead itself)] | BTC | 5 | 230 | +27.9 | +16.7 | +11.2 | -7.5 (22) | 34 | 59% | -9.4 | +27.9 (230) |
| 6. Trust per coin [ENGINE CHANGE (the Lead itself)] | ETH | 3 | 362 | +42.3 | +7.0 | +35.4 | +5.1 (43) | 53 | 56% | -17.9 | +42.9 (358) |
| 7. Centring per coin and trust per coin [ENGINE CHANGE (the Lead itself)] | BTC | 5 | 235 | +27.4 | +16.2 | +11.3 | -7.5 (22) | 34 | 58% | -9.4 | +27.4 (235) |
| 7. Centring per coin and trust per coin [ENGINE CHANGE (the Lead itself)] | ETH | 3 | 347 | +42.6 | +4.4 | +38.1 | +5.1 (43) | 51 | 57% | -19.4 | +43.2 (343) |
| 8. Centre only the never-negative readings [ENGINE CHANGE (the Lead itself)] | BTC | 5 | 234 | +28.0 | +11.2 | +16.9 | -9.4 (25) | 34 | 58% | -13.4 | +28.0 (234) |
| 8. Centre only the never-negative readings [ENGINE CHANGE (the Lead itself)] | ETH | 3 | 372 | +21.7 | +2.7 | +19.0 | +4.4 (46) | 55 | 54% | -22.8 | +23.7 (367) |

## The choice (first half only)

- 1. Walk-forward bar per coin (H135 F): first half, both coins +46.2R; not eligible (ETH first half +6.9R below OLD's +9.1R)
- 2. ETH bar matched to the old bar's pickiness: first half, both coins +42.5R; eligible
- 3. ETH long only when BTC's Lead agrees: first half, both coins +24.9R; not eligible (ETH first half -6.4R below OLD's +9.1R)
- 4. ETH long only when both Leads pass: first half, both coins +39.5R; not eligible (ETH first half +8.2R below OLD's +9.1R)
- 5. Centring per coin: first half, both coins +24.6R; not eligible (ETH first half +0.5R below OLD's +9.1R)
- 6. Trust per coin: first half, both coins +23.7R; not eligible (BTC first half +16.7R below OLD's +21.4R; ETH first half +7.0R below OLD's +9.1R)
- 7. Centring per coin and trust per coin: first half, both coins +20.6R; not eligible (BTC first half +16.2R below OLD's +21.4R; ETH first half +4.4R below OLD's +9.1R)
- 8. Centre only the never-negative readings: first half, both coins +13.8R; not eligible (BTC first half +11.2R below OLD's +21.4R; ETH first half +2.7R below OLD's +9.1R)

Chosen: **c2_eth_matched_bar**. the most first-half R among the eligible (bar/join candidates only)

## The five points for the chosen candidate

- 1_whole_span_49R: **FAIL** {"BTCUSDT": {"r": 49.30332416940398, "needs": 49.0}, "ETHUSDT": {"r": 38.06681485674345, "needs": 49.1}}
- 2_both_halves_at_or_above_old: **FAIL** {"BTCUSDT": {"h1": {"r": 31.26379334789681, "old": 21.408501263102675}, "h2": {"r": 18.03953082150716, "old": 16.079578149145068}}, "ETHUSDT": {"h1": {"r": 11.197989057047995, "old": 9.119341172101647}, "h2": {"r": 26.868825799695465, "old": 39.978211811328286}}}
- 3_holdout_not_below_old: **PASS** {"BTCUSDT": {"r": -10.339330871675065, "n": 21, "old": -10.911555894148073, "today": -10.339330871675065}, "ETHUSDT": {"r": 5.498989124062961, "n": 30, "old": 1.8123632566178198, "today": 2.0867276652179623}}
- 4_worst_fall_within_2R_of_old: **PASS** {"BTCUSDT": {"fall": -13.019456020651404, "old": -12.688881752734467}, "ETHUSDT": {"fall": -11.296369549520758, "old": -13.432707564949514}}
- 5_members_copy_not_below_old: **FAIL** {"BTCUSDT": {"r": 49.30332416940398, "n": 231, "old": 37.48807941224774, "old_n": 197}, "ETHUSDT": {"r": 37.48739574851061, "n": 293, "old": 48.51653041752256, "old_n": 296}}

## Notes

- Candidate 1 picks {'BTCUSDT': 1.0, 'ETHUSDT': 4.0} (first-half table in result.json).
- Candidate 2's ETH bar: 3.73 ({"q_share_old_first_half": 0.2829827915869981, "old_first_half_longs": 523, "today_first_half_longs": 544, "share_today_at_bar": 0.2849264705882353}).
- H134 btc_only (quoted, not rerun): BTC +37.9R, ETH +35.6R.
- Run: server, nice 19, 679 s; 0 refits, 356 from the cache.
