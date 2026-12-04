# Undervisited Radar

A forecaster for make.fun's "Undervisited Radar: Rank the Next Roblox
Breakout" bounty. Given one JSON snapshot of Roblox games — each with
total visits, favorites, average session length, days since release and
14 days of daily visits — it outputs a ranked shortlist (at most 10
ids) of the games under 25,000 visits it expects to pass 100,000 visits
within the next 30 days, most likely first.

## How to run

```sh
python3 main.py
```

The program reads every `*.in` file in `$MAKEFUN_INPUT_DIR` (default
`/input`) and writes one `*.out` per input into `$MAKEFUN_OUTPUT_DIR`
(default `/output`). Each output is a single JSON line such as
`{"ranked": ["g123", "g45"]}`. It uses only the Python standard library,
makes no network calls, keeps no state between runs, and is fully
deterministic: the same input always produces the same bytes.

## Approach

For every eligible game (under 25,000 visits) the program builds a
breakout probability from features of its 14-day history:

- **Robust trend.** The Theil–Sen slope of log daily visits — the
  median of all pairwise day-to-day growth rates — so a single viral
  day cannot fake sustained growth.
- **Robust level.** The median of the daily visits after removing the
  fitted trend, again immune to one-day spikes.
- **Staying power.** Favorites as a share of visits and average session
  length, both noisy signals in the simulation of whether growth lasts.
- **Headroom and age.** How far the game still is from 100,000 visits,
  how long it has been out, and how many days of history it has.
- **Spike check.** When one day towers over the robust level, or the
  history is only a few days long, the slope is capped at the typical
  breakout growth rate instead of being trusted at face value.

Those features feed a logistic model whose weights were fitted on the
kit's 12 public practice snapshots. The snapshot's overall drift (total
visits on the last day versus the first day, summed over all games)
gates the empty answer: in a week that drifts down with no strong
growers, nothing breaks out, and the correct answer is `[]`.

Finally, the list length is not fixed at 10. The program picks the
prefix length that maximises the expected checker score under the
model's probabilities: short lists in quiet weeks, full lists in viral
weeks, because every extra wrong pick dilutes the score.

## Practice results

Scored locally with the kit's checker on the 13 public examples
(bar 0.4 on the practice snapshots, 1.0 on the brief's example):

| case | score | case | score | case | score |
|------|-------|------|-------|------|-------|
| ex1  | 1.000 | p05  | 0.553 | p09  | 0.760 |
| p01  | 0.195 | p06  | 0.638 | p10  | 1.000 |
| p02  | 0.637 | p07  | 0.713 | p11  | 1.000 |
| p03  | 0.637 | p08  | 0.931 | p12  | 1.000 |
| p04  | 0.562 |      |       |      |       |

Total 9.625 out of 13, with 12 of 13 cases passing. The three
no-breakout weeks (p10–p12) are all answered with an empty list and
score 1.000. The one miss is p01, a quiet week where the model's top
picks did not include enough of the two breakouts.

*Revision 3 (2026-12-04): recalibrated the slope weight in the logistic
model (W[0] 0.1671 → 0.2340, ×1.4), lifting the total from 9.428 to
9.625 with no case regressing — p04, p05, p06 and p07 all improved.*

## Notes

- **Runtime.** About 0.05 seconds per snapshot on this machine, far
  inside the 2-second cap per case, including the Python start-up.
- **Quiet weeks.** When the platform drifts down and no game looks
  strong, the program answers `[]` rather than guessing: a wrong pick
  in a no-breakout week scores 0, while the empty list scores 1.
- **What the model cannot see.** A few games sit flat at the snapshot
  and only start rising inside the 30 days after it; nothing in the
  snapshot predicts those, so no entry can catch them all.

Entry for the make.fun bounty "Undervisited Radar: Rank the Next
Roblox Breakout" ($500 in USDC).
