#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games under 25,000 visits most likely
to pass 100,000 visits within the 30 days after the snapshot.

Method, fitted on the 12 public practice snapshots (see README.md):
  * Only games with fewer than 25,000 total visits are eligible.
  * Per game, from its 14 daily visit counts, favorites, average session
    length and days since release:
      - robust trend: Theil-Sen slope of log(daily + 1) against day;
      - robust current level: median of trend-adjusted daily visits, so a
        one-day spike cannot fake growth;
      - staying-power priors: favorites / visits and session length;
      - history length and days since release as age terms;
      - flat-projection ratio: projected 30-day visits / 100,000.
  * A logistic function of those features gives each game's breakout
    probability. Short-history launches get a low prior slope (their slope
    is noise); spike-dominated histories get their slope capped.
  * Platform drift gate: the snapshot's overall drift (sum of last-day
    visits / sum of first-day visits across all games) tells quiet weeks
    from weeks where nothing broke out. Below the gate the answer is an
    empty list, which is the only passing answer for a nothing week.
  * The list length follows the drift band: short lists when confidence is
    low (quiet weeks), fuller lists in viral weeks.

Input/output contract: the harness mounts one case per run at
$MAKEFUN_INPUT_DIR/<id>.in (default /input) and expects the answer at
$MAKEFUN_OUTPUT_DIR/<id>.out (default /output). Every *.in file found is
answered. Standard library only, deterministic, no network, no randomness.
"""

import json
import math
import os
import statistics
import sys

ELIGIBLE_MAX = 25000
TARGET = 100000
FORECAST_DAYS = 30

# Logistic weights fitted on the 12 public practice snapshots by plain
# gradient descent (logistic regression, L2 = 1.0, 400 passes, lr = 0.05).
# Feature order: loglevel, slope, fav, sess, logage, logratio, spike, m.
MU = (4.607, 0.012, 0.052, 13.899, 3.573, -2.201, 1.965, 11.932)
SD = (1.533, 0.065, 0.030, 7.748, 1.582, 1.499, 1.257, 4.028)
W = (0.252, 0.380, 0.181, 0.121, -0.088, 0.403, -0.194, -0.002)
B = -3.408

# Platform drift below this looks like a week where nothing broke out.
GATE_DRIFT = 1.05
# Minimum breakout probability for a game to be listed at all.
THRESH = 0.20


def theil_sen(xs, ys):
    """Median of all pairwise slopes: a robust slope for log daily visits."""
    slopes = []
    for a in range(len(xs)):
        for b in range(a + 1, len(xs)):
            slopes.append((ys[b] - ys[a]) / (xs[b] - xs[a]))
    return statistics.median(slopes) if slopes else 0.0


def features(g):
    """Feature tuple for one game, in the order MU/SD/W expect."""
    d = g["daily_visits"]
    n = len(d)
    m = sum(1 for v in d if v > 0)
    xs = []
    ys = []
    for i, v in enumerate(d):
        if v > 0:
            xs.append(i)
            ys.append(math.log(v + 1))
    slope = theil_sen(xs, ys)
    # Robust current level: median of trend-adjusted daily visits.
    adj = []
    for i, v in enumerate(d):
        if v > 0:
            adj.append(v * math.exp(-slope * (i - (n - 1))))
    level = statistics.median(adj) if adj else 0.0
    spike = (max(d) / level) if level > 0 else 0.0
    # A spike-dominated history cannot be trusted for its slope.
    s = slope
    if spike > 2.0:
        s = min(s, 0.15)
    # Short histories: the slope is noise, so use a low prior slope.
    if m <= 5:
        s = min(max(s, 0.02), 0.06)
    # Flat projection: current level grown at the (capped) slope for 30 days.
    proj = 0.0
    if level > 0:
        sc = min(s, 0.15)
        proj = level * sum(math.exp(sc * t) for t in range(1, FORECAST_DAYS + 1))
    ratio = (g["visits"] + proj) / TARGET
    return (
        math.log(max(level, 1.0)),
        s,
        g["favorites"] / max(1, g["visits"]),
        g["avg_session_min"],
        math.log(max(g["days_since_release"], 1)),
        math.log(max(ratio, 1e-6)),
        min(spike, 5.0),
        float(m),
    )

def probability(f):
    """Logistic breakout probability for a feature tuple."""
    s = B
    for wi, fi, mu, sd in zip(W, f, MU, SD):
        s += wi * (fi - mu) / sd
    if s > 30.0:
        return 1.0
    if s < -30.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-s))


def rank_snapshot(snap):
    """Ranked shortlist of game ids for one snapshot, or [] for a quiet week."""
    games = snap["games"]
    first = sum(g["daily_visits"][0] for g in games)
    last = sum(g["daily_visits"][-1] for g in games)
    drift = (last / first) if first > 0 else 1.0
    # Nothing-broke-out weeks pass only with an empty list.
    if drift < GATE_DRIFT:
        return []
    scored = []
    for g in games:
        if g["visits"] >= ELIGIBLE_MAX:
            continue
        p = probability(features(g))
        if p >= THRESH:
            scored.append((p, g["id"]))
    # Highest probability first; id breaks ties deterministically.
    scored.sort(key=lambda t: (-t[0], t[1]))
    # List length follows the week: quiet weeks hold few breakouts, viral
    # weeks hold more than ten, so longer lists only pay off when drift is high.
    if drift < 1.3:
        kmax = 3
    elif drift < 1.7:
        kmax = 8
    else:
        kmax = 10
    return [gid for _, gid in scored[:kmax]]


def answer_file(in_path, out_path):
    """Read one snapshot, write its ranked shortlist (empty on any error)."""
    try:
        with open(in_path, "r", encoding="utf-8") as fh:
            snap = json.load(fh)
        picks = rank_snapshot(snap)
    except Exception:
        picks = []
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"ranked": picks}, fh)
        fh.write("\n")

def main():
    # Single-file mode, handy for local checks: main.py <in> <out>.
    if len(sys.argv) >= 3:
        answer_file(sys.argv[1], sys.argv[2])
        return
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        case = name[:-3]
        answer_file(
            os.path.join(in_dir, name),
            os.path.join(out_dir, case + ".out"),
        )


if __name__ == "__main__":
    main()
