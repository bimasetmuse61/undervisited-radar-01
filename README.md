# Undervisited Radar: Rank the Next Roblox Breakout

A program that reads one snapshot of Roblox game records and writes a
ranked shortlist of the games under 25,000 total visits most likely to pass
100,000 visits within the following 30 days.

## How it works

Only games with fewer than 25,000 total visits are eligible. Each game is
scored by a logistic function of eight features, fitted on the 12 public
practice snapshots by plain gradient descent (logistic regression, L2 = 1.0,
400 passes, learning rate 0.05):

| feature | meaning |
| --- | --- |
| `loglevel` | log of the robust current level: median of trend-adjusted daily visits, so a one-day spike cannot fake growth |
| `slope` | robust trend: Theil-Sen slope of log(daily + 1) against day |
| `fav` | favorites / total visits (staying-power prior) |
| `sess` | average session length in minutes (staying-power prior) |
| `logage` | log days since release |
| `logratio` | log of the flat-projection ratio: (visits + projected 30-day visits) / 100,000 |
| `spike` | max daily visits / robust level |
| `m` | history length: number of days with visits > 0 |

Two guards keep the slope honest:

* **Spike-dominated histories** (spike ratio above 2) get their slope
  capped at 0.15 — a single big day is not growth.
* **Short-history launches** (5 or fewer days of history) get a low prior
  slope in [0.02, 0.06] — with two or three noisy days the slope is not
  evidence, so the model leans on the level and the priors instead.

Fitted weights (feature order as above):

```
MU = (4.607, 0.012, 0.052, 13.899, 3.573, -2.201, 1.965, 11.932)
SD = (1.533, 0.065, 0.030, 7.748, 1.582, 1.499, 1.257, 4.028)
W  = (0.252, 0.380, 0.181, 0.121, -0.088, 0.403, -0.194, -0.002)
B  = -3.408
```

## Week type and list length

The snapshot's overall drift — sum of last-day visits divided by sum of
first-day visits across all games — reveals the kind of week: nothing
weeks drift below ~1.0, quiet weeks sit near 1.2, normal weeks near 1.4–1.6,
viral weeks near 1.8–2.4. The program uses that:

* drift below **1.05** → output an **empty list**. A week where nothing
  broke out passes only with an empty list, and a short list there would
  score 0.
* otherwise list games with breakout probability **≥ 0.20**, up to a
  length that follows the drift band: **3** picks when drift < 1.3 (quiet
  weeks hold only 2–4 breakouts, so extra picks just dilute the score),
  **8** when drift < 1.7, **10** in viral weeks (which hold 11–18).

## Running it

The harness runs one case per invocation, with the snapshot mounted at
`$MAKEFUN_INPUT_DIR/<id>.in` (default `/input`) and the answer expected at
`$MAKEFUN_OUTPUT_DIR/<id>.out` (default `/output`):

```
python3 main.py
```

Every `*.in` file found in the input directory is answered. For a single
file, `python3 main.py <input> <output>` also works. Standard library
only, deterministic (ties break by game id), no network, no randomness,
about 0.05–0.15 s per case — far under the 2 s cap.

## Practice results

Scored with the kit's official checker on all 13 public examples
(bar 1.0 for ex1, 0.4 for the practice snapshots):

| case | score | result |
| --- | --- | --- |
| ex1 | 1.0000 | pass |
| p01 | 0.0000 | fail — one breakout is a 3-day launch with declining counts and no snapshot signal; not chased at the cost of the other cases |
| p02 | 0.6131 | pass |
| p03 | 0.7654 | pass |
| p04 | 0.5148 | pass |
| p05 | 0.6367 | pass |
| p06 | 0.6336 | pass |
| p07 | 0.5658 | pass |
| p08 | 0.8643 | pass |
| p09 | 0.7753 | pass |
| p10 | 1.0000 | pass (empty list, nothing broke out) |
| p11 | 1.0000 | pass (empty list, nothing broke out) |
| p12 | 1.0000 | pass (empty list, nothing broke out) |

**Total 9.3690, 12 of 13 passing.** Two full runs produce byte-identical
output on every case.
