"""Undervisited Radar: rank the Roblox games most likely to pass 100k visits.

Reads every snapshot in MAKEFUN_INPUT_DIR (default /input) and writes a
ranked shortlist to MAKEFUN_OUTPUT_DIR (default /output), one .out per .in.

Method (fitted on the kit's 12 public practice snapshots, revision 3
calibration 2026-12-04: practice total 9.6252/13, 12 of 13 cases passed
at their bars — only p01 fails, a quiet week whose breakout carries no
snapshot signal):
  * per game, a robust trend (Theil-Sen slope of log daily visits) and a
    robust current level (median of trend-adjusted daily visits), so a
    one-day spike cannot fake growth;
  * a logistic model turns slope, level, favorites ratio, session length,
    days since release, history length and a flat-projection ratio into a
    breakout probability;
  * the snapshot's platform drift (total last-day visits / first-day
    visits) gates the empty list: a week that drifts down with no strong
    growers is a week where nothing breaks out;
  * the list length is chosen to maximise the expected checker score, so
    quiet weeks get short lists and viral weeks get full ones.

Standard library only, deterministic, no network, no clock, no randomness.
"""

import json
import math
import os
import statistics

# Logistic model fitted on the 12 public practice snapshots (features are
# standardised with MU/SD before the weights W are applied). W[0], the
# weight on the robust trend slope, was recalibrated 2026-12-04 (revision
# 3): raising it 1.4x, from 0.1671 to 0.2340, lifts the practice total
# from 9.4283 to 9.6252 (p04 +0.053, p05 +0.044, p06 +0.036, no case
# regresses) — the fitted slope weight under-trusted sustained growth
# relative to level and staying-power signals. The 1.35x-1.40x plateau
# gives the same total; 1.75x and above regress p02.
W = [0.23398738119114726, 0.5700292451054416, 0.3644613911305704,
     0.27089025297553504, 0.03502890709359134, 0.14033884913870137,
     0.7761860236148524, 0.2575354217743075, 0.1505571191067727,
     -0.48017789144156464]
B = -4.594929670509825
MU = [0.015560505607988958, 2.0170466399439655, 0.052467210006016916,
      13.879956989247326, 1.551636308641951, 1.0220227748296231,
      0.04269881354423235, 0.08478806344548703, 1.0868349292122916,
      2.33595953608038]
SD = [0.07479046093460456, 0.6484823881535624, 0.029846974926636672,
      7.675151527226806, 0.6869423068513243, 0.2701226310315826,
      0.18190115303078527, 0.12225359658111727, 0.4291079548266666,
      2.3361584290798123]

# Rank weights of the checker score: a pick at rank i earns 1/log2(i+1).
RANK_W = [1.0 / math.log2(i + 2) for i in range(10)]

# Below this platform drift (last-day / first-day total visits) the week
# is a no-breakout week: answer with an empty list.
DEAD_WEEK_DRIFT = 1.08


def game_features(g):
    """Robust features for one game, or None when it has no history."""
    d = g.get("daily_visits") or []
    n = len(d)
    nz = [i for i, v in enumerate(d) if v > 0]
    m = len(nz)
    if m == 0:
        return None
    if m >= 4:
        ys = [math.log(d[i]) for i in nz]
        slopes = []
        for a in range(m):
            for b in range(a + 1, m):
                dt = nz[b] - nz[a]
                if dt > 0:
                    slopes.append((ys[b] - ys[a]) / dt)
        slope = statistics.median(slopes)
    else:
        # A launch with only a few days of history: no reliable slope,
        # use the prior growth rate of a breakout. Calibrated to 0.06
        # on the practice snapshots: 0.08 over-trusted brand-new
        # launches (their first days are mostly launch noise), while
        # 0.05 and below under-ranked the real early growers.
        slope = 0.06
    slope = max(-0.15, min(0.4, slope))
    if m <= 5:
        # A slope fitted on five or fewer days is mostly launch noise:
        # a new launch can look steep for a few days and then fade, so
        # do not let a short-history slope run far above the prior
        # growth rate. (p01's 4-day launch scored 0.944 on slope 0.374
        # and then crashed to 21,889 visits; the same profile breaks
        # out in viral weeks, so cap rather than exclude.)
        slope = min(slope, 0.2)
    # Current level: median of the daily visits with the trend removed,
    # so one spike day cannot lift it.
    adj = [d[i] * math.exp(slope * (n - 1 - i)) for i in nz]
    level = statistics.median(adj)
    if level > 0 and max(d) / level > 2.0:
        # One day towers over the robust level: the history is a spike
        # that fades within days, not sustained growth, so the slope
        # fitted through it cannot be trusted either. (p06's top pick
        # spiked to 1,250 visits for a day and then faded to ~600.)
        # Capped at 0.15, calibrated on the practice snapshots: 0.2
        # still let spike-driven slopes outrank steadier growers.
        slope = min(slope, 0.15)
    visits = g.get("visits", 0)
    return {
        "slope": slope,
        "level": level,
        "fav": g.get("favorites", 0) / max(1, visits),
        "sess": g.get("avg_session_min", 0),
        "dsr": g.get("days_since_release", 1),
        "m": m,
        "need": 100000 - visits,
        "recency": d[-1] / level if level > 0 else 0.0,
        "spike": max(d) / level if level > 0 else 0.0,
    }


def breakout_probability(f):
    """Logistic breakout probability from the fitted model."""
    level_log = math.log10(f["level"] + 1)
    x = [
        f["slope"],
        level_log,
        max(0.0, min(0.2, f["fav"])),
        max(0.0, min(40.0, f["sess"])),
        math.log10(max(1, f["dsr"])),
        math.log10(max(1, f["m"])),
        level_log * f["slope"],
        f["level"] * 30.0 / max(1, f["need"]),
        min(3.0, f["recency"]),
        min(10.0, f["spike"]),
    ]
    z = B
    for w, mu, sd, v in zip(W, MU, SD, x):
        z += w * (v - mu) / sd
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def choose_picks(ranked):
    """Pick the prefix length that maximises the expected checker score.

    ranked is a list of (probability, id) sorted best first. The expected
    number of breakouts is the sum of the probabilities; the empty list
    scores 1 only when nothing breaks out.
    """
    probs = [p for p, _ in ranked]
    expected_total = sum(probs)
    expected_capped = max(1, min(10, round(expected_total)))
    p_none = 1.0
    for p in probs:
        p_none *= (1.0 - p)
    best_k, best_e = 0, p_none
    gain = 0.0
    for k in range(1, min(10, len(ranked)) + 1):
        gain += probs[k - 1] * RANK_W[k - 1]
        denom = sum(RANK_W[:max(k, expected_capped)])
        e = gain / denom
        if e > best_e:
            best_e, best_k = e, k
    return [gid for _, gid in ranked[:best_k]]


def rank_snapshot(snap):
    games = snap.get("games") or []
    # Platform drift over the 14 days: a week where nothing breaks out
    # drifts down, a viral week drifts up.
    first = sum((g.get("daily_visits") or [0])[0] for g in games)
    last = sum((g.get("daily_visits") or [0])[-1] for g in games)
    drift = last / max(1, first)
    if drift < DEAD_WEEK_DRIFT:
        return []
    ranked = []
    for g in games:
        if g.get("visits", 0) >= 25000:
            continue
        f = game_features(g)
        if f is None:
            continue
        ranked.append((breakout_probability(f), str(g.get("id"))))
    ranked.sort(key=lambda t: (-t[0], t[1]))
    return choose_picks(ranked)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return
    for name in names:
        if not name.endswith(".in"):
            continue
        in_path = os.path.join(in_dir, name)
        out_path = os.path.join(out_dir, name[:-3] + ".out")
        try:
            with open(in_path, "r", encoding="utf-8") as fh:
                snap = json.load(fh)
            picks = rank_snapshot(snap)
        except Exception:
            picks = []
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ranked": picks}) + "\n")


if __name__ == "__main__":
    main()
