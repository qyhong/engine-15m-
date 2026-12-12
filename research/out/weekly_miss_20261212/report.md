# Why the strong calls missed in the week to 12 Dec 2026 (post-mortem, descriptive, no verdict)

Source: every live journal entry 10 Nov to 12 Dec 07:00 UTC, as published then (`slim.jsonl.gz`, cut by hand from the box's
journal). `look.py` -> `look.txt`. "Strong" = Lead at 5 points or more either way; "right" = the sign of the move 24 hours later
(the page grades with the 1.5 ATR barrier, so its percentages differ a little).

1. **It was one mistake, not many.** Since 12 Nov every strong BTC call was DOWN: one unbroken run of 1,452
   calls; ETH almost the same. They overlap, so a week of them is about one independent bet, not 54.
2. **What happened.** BTC fell to 41,328 on 5 Dec 13:00 and then bounced 23.3% to 50,968 by 9 Dec 17:15 (ETH +20.2%). Into the low
   the strong calls were 92% right (BTC) and 85% (ETH). After it the engine kept calling DOWN: BTC 22% right, ETH 64%.
3. **What pushed it.** `levels` (support and resistance) gave -4.2 to -4.9 points of a Lead of about -6 to -8; no other card gave
   more than 1. Same pattern as H113: after a capitulation low the Lead takes most of a day or longer to turn.
4. **Already changed.** The centred Lead (v5.2.17, 8 Dec 11:35 UTC) took that standing lean out: the mean Lead went from -4.6 to
   -0.6 (BTC) and -4.7 to -0.8 (ETH) in the two days either side. Since then there has been NO strong call on either coin.
   The market also turned in those days, so not all of the change is the switch.
5. **A label fault on the page.** `learning` and `horizon_skill` grade the odds the CURRENT mind would have given on past days (the
   store is recomputed), not the odds published then. The page's "12 of 54 strong calls right in 7 days, 61.5% in 30" are
   therefore recomputed figures. As published, calls made 5 to 8 Dec: BTC 53 of 149 (36%), ETH 101 of 154 (66%).
   Fix: an "as published" record kept beside it (done with the long/short report card, think15-v5.2.22).

Nothing in the engine was found broken. The weekly overconfidence alarm stayed quiet by design: it rings after two weeks in a row.
