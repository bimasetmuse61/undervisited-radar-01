# Undervisited Radar

Ranks the Roblox games under 25,000 visits most likely to pass 100,000
visits within 30 days, from a JSON snapshot of daily visits.

Run: `python3 main.py` — it reads every `*.in` in `$MAKEFUN_INPUT_DIR`
(default `/input`) and writes a ranked shortlist to `$MAKEFUN_OUTPUT_DIR`
(default `/output`), one `.out` per `.in`.

Method: robust trend (Theil-Sen slope of log daily visits) and robust
current level (median of trend-adjusted daily visits) feed a logistic
model fitted on the kit's 12 practice snapshots; platform drift gates
the empty list for no-breakout weeks, and the list length maximises the
expected checker score. Standard library only, deterministic.

Entry for make.fun's "Undervisited Radar: Rank the Next Roblox Breakout"
bounty ($500 in USDC).
