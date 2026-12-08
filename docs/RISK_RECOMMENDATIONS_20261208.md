# Three risks: what I would do (8 Dec 2026)

**In three lines**
1. Add a "stop and ask a human" switch when a member is down 20R from their best. It pauses new joins only.
2. Do not switch on the centred cards now. Look again on 8 Mar 2027.
3. Turn on the exit-fills record now. Read it after 30 exits. Worry above 25 bps an exit.

Words: **R** = the money risked on one trade. **bps** = hundredths of a percent (100 bps = 1%).
These are recommendations only. Nothing here is a proven edge. History is old prices, not proof.

---

## 1. No "we have lost too much, stop" rule

**What it is.** The vault stops a bad day. It does not stop a bad year.

**What history says (H148, members' 496 longs).**
- A normal year falls about 9R at its worst point.
- One year in twenty falls about 19R.
- One year in a hundred falls about 25R.
- The worst fall so far was 20R. About one year in six ends down.

**Two different things.**
- A *brake* changes trade size to make results better. We tested four (H143). None passed. Do not add one.
- A *circuit-breaker* only stops and asks you. It does not try to earn more. It is a seat belt.

**Options.**
- A. Nothing. A member can keep falling with no one asked.
- B. Circuit-breaker at 15R. Safe, but it will trip in ordinary bad years.
- C. Circuit-breaker at 20R. Trips only when things are as bad as the worst we have ever seen.

**Pick: C, at 20R below the member's best point.**

**Why.** 20R is the edge of what history has shown. Below that, we are somewhere new, and a human should look.
Lower than that and it rings in normal years, and people learn to ignore it.

**In account terms.** I could not find the vault's risk per trade in this project, so both:
- At 1% risk a trade: 20R is about 20% of the account.
- At 2% risk a trade: 20R is about 40% of the account.

If 40% feels like too much, the fix is a smaller risk per trade. A tighter breaker at 2% would trip in normal
years (a normal year already falls about 17% there).

**When it trips.**
- That member takes no new joins.
- Open trades stay exactly as they are. Stops are never touched. Exits run as normal.
- You get a Telegram message.
- Only a human switches it back on.

**You would need to say yes to:** the level (20R), counted per member from their best point, and "pause new joins
only". The AI Trading session builds it, because it lives in the vault. Mind 15 changes nothing.

---

## 2. The "centred cards" swap (was planned for today)

**What it is.** A fix for cards that always lean one way. It is built and switched OFF
(`centred_prior_groups` is empty). Switching it on changes the Lead number the vault filters on.

**What history says for members (longs only, same bars 5.0 / 3.0). I checked the result files; the numbers match.**
- Without it (today): +86.6R on 496 trades. Worst fall 20R. Last year: -9.1R.
- With it: +72.5R on 589 trades. Worst fall 21R. Last year: -8.3R.
- So: more trades, less made, about 14R lower. ETH longs do worse with it (+23R against +49R).
- It did help shorts a lot (-43R to about 0). But members do not take shorts.

**Live paper so far.** The paper book `m_centred_trail` started on 3 Dec. That is five days. The laptop's
scoreboard copy is from 16 Nov, so it holds nothing for this book. I did not look on the server. There is no
live evidence yet, either way.

**Would the Lead bars need changing?** Yes, most likely. The centred Lead has a different scale. With the same bars
it lets in about one fifth more trades, each worth less. A test that picked bars fresh chose different ones
(BTC 1.0, ETH 4.0 in H135). New bars would need their own registered test, and the vault's filter would have to
change on the same day.

**Options.**
- A. Switch on today, both coins.
- B. Keep it off for good.
- C. Wait. Let the paper book run. Decide later.

**Pick: C. Keep it off. Look again on 8 Mar 2027.**

**Why.** For the members you have today, history says it costs, not helps. It also moves the number their filter
uses, with bars made for the old number. Waiting costs nothing: the paper book keeps running. Three months gives
about 20 long joins to look at. It becomes worth a fresh look sooner only if members start taking shorts again.

**You would need to say yes to:** "not today", and the 8 Mar date. Before any later switch: a bar test first, and
the AI Trading session told first.

---

## 3. We do not know what exits really cost

**What it is.** The paper book guesses the cost of getting out. Nobody has measured the real one.

**What we know.**
- Paper assumes 10 bps a side, fee and slippage together. So 20 bps a round trip.
- Entries, measured on 19 joins: about 0 to 4 bps of slippage. Fine. Joining late is what costs.
- Exits: not measured. Stops fill in fast moves, so this is where a bad surprise would hide.
- All 19 fills seen were shorts. Members are long only now. So longs are not measured at all.

**Options.**
- A. Leave the record off. Keep guessing.
- B. Turn the record on. Change nothing else. Read it after 30 exits.
- C. Turn it on and also raise the paper cost now, before any data.

**Pick: B.**

**What to measure first.** Stop exits on longs: price meant, price got, fee. Shown in bps and in R, per coin.

**How many before reading.** 30 exits. Fewer is noise. A quick peek at 10 is fine, only to check the record works.

**What number is worrying** (a typical stop is about 300 bps away, so 30 bps is 0.1R):
- Up to 10 bps an exit, fee included: paper was fair.
- 10 to 25 bps: paper is a bit rosy. Watch.
- Above 25 bps on average: worrying. That is about 0.05R a trade lost, near a third of the 0.17R an average
  trade made in history. Then re-run the main tests at the real cost.
- Any single stop filled more than 100 bps away (a third of an R): look at that one by hand.

**You would need to say yes to:** the AI Trading session switching the record ON, and a small export leaving the
box (coin, side, bps and fee only; no member figures).

---

## Follow-up, 8 Dec

**1. The 20R breaker.** Not built in the vault (that is the AI Trading session's, on your yes there). The spec to
forward is docs/MAX_DD_BREAKER_PROPOSAL.md. Mind 15 now watches its paper copy of the members' trades and sends a
card at 15R below its best, at 20R ("the proposed breaker would trip now") and when back under 10R. Paper copy
only, not the members' real results.

**2. Centred cards: kept off.** Live paper record of `m_centred_trail`, read on the server (scoreboard of 05:03 UTC,
8 Dec; BTC and ETH, trades closed since its start on 3 Dec 09:00 UTC):

| Book | Trades | Sum R | Won | Longs |
| --- | --- | --- | --- | --- |
| `m_centred_trail` (centred, paper) | 8 | +4.95R | 6 | 0 |
| `b_trail_setups` (today's book, same days) | 6 | +2.57R | 4 | 0 |

- Every trade was a short. Both books are short on both coins now.
- So there is no long trade yet: nothing on what members would get. Four days of shorts in a falling market say
  nothing either way.
- Decision record: **kept off on 8 Dec 2026 per the risk advice; look again on 8 Mar 2027, about 20 paper long
  joins.** New Lead bars would need their own registered test. `centred_prior_groups` stays empty.
- **Overruled later on 8 Dec 2026:** the owner said "Yes, swap now"; think15-v5.2.17 (BTC and ETH on the centred
  Lead) was deployed at 11:35 UTC.

**3. Exit prices.** The AI Trading session switched its exit-fills record ON at 04:59 UTC on 8 Dec. Mind 15 has a
reader for its export (`research/read_exit_fills.py`), registered as H149 before any number exists. Read after 30
exits.
