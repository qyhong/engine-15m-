# Proposal: a 20R breaker on new joins (for the AI Trading session)

From Mind 15, 8 Dec 2026. A spec to forward. Mind 15 builds nothing in the vault and changes nothing it sends.
**The decision is the owner's, with the AI Trading session.**

Words: **R** = the money risked on one trade (entry to first stop). A member's fall is counted from their best point.

## What it is

A seat belt. When a member's account has fallen 20R from its best point, that member stops taking NEW joins
until a person switches them back on. It does not try to make more money. It stops and asks.

## Why

- The vault has a daily loss brake. It has no limit on a long fall.
- History (H148: the members' 496 longs, 10,000 one-year draws):
  - a normal year falls about 9R at its worst point;
  - **one year in twenty falls about 19R**;
  - one year in a hundred falls about 25R;
  - the worst fall so far was 20R.
- So 20R is the edge of what history has shown. Below it, things are new and a person should look.
  A lower level would ring in ordinary bad years and get ignored.

## In account terms

| Risk per trade | 20R is about |
| --- | --- |
| 1% of the account | 20% of the account |
| 2% of the account | 40% of the account |

If 40% is too much, the fix is a smaller risk per trade, not a tighter breaker: at 2% a normal year already falls
about 17%, so a tighter level would trip in normal years.

## Plainly

- **H143 tested four sizing brakes** (half size or pause after a fall, half size or pause after a losing run).
  **None helped**: each cost more than it saved, or saved too little. So this is not a brake.
- **This is a safety limit, not a return improver.** On 6.6 years of history it would have tripped once (the worst fall,
  20.3R). When it trips, it may stop a member just before a recovery. That is the price of a person looking.
- Nothing here is a proven edge. History is old prices, not proof.

## The rule

1. **Per member.** Track the account's best point and the fall from it, after each closed position.
   In R (sum of closed trades' R) or in % of the account's best equity. Pick one and log which.
   Suggested: R, so it does not depend on each member's size. In % at 1% risk the same level is 20%.
2. **At 20R below the best point: pause NEW joins only** for that member.
3. **Never touch open positions.** Their stops, targets, trail moves and exits run exactly as normal.
4. **Telegram ping** to the owner when it trips (a money alert: not held at night).
5. **Re-armed only by a person.** No automatic restart, not after a recovery and not after a time.
   On re-arm, the best point resets to the account's level at that moment (state this in the log).
6. A warning at 15R (no action) is optional. Mind 15 already sends 15R / 20R / recovered cards on its paper copy.

## What to log (one line per event)

- Each closed position: member id (vault side only), coin, R of the trade, running sum, best point, fall.
- Trip: time UTC, member, fall in R and %, best point and when it was set, the setup that would have been joined next.
- Each setup skipped while paused: time, coin, side, Lead (so the cost of the pause can be counted later).
- Re-arm: time UTC, who re-armed, fall at that moment, new best point.

No member figures leave the box. Mind 15 needs none.

## What Mind 15 does today (built 8 Dec 2026)

`engine15/members_view.py` keeps a **paper copy** of the members' join rule (Lead above 5.0 BTC / 3.0 ETH, longs only,
the FORCED skip). It sums that copy's R and sends Telegram cards: at 15R below its best, at 20R ("the proposed 20R
breaker would trip now"), and when back under 10R. It is the paper copy, not the members' real results, and it
changes nothing.

## To decide

- The owner: yes or no to 20R, counted per member from their best point, pausing new joins only.
- The AI Trading session: builds it in the vault if the owner says yes there.
