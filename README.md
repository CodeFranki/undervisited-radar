# Undervisited Radar — make.fun entry

Bounty: **Undervisited Radar: Rank the Next Roblox Breakout**
(`u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4`).
Reward **$500** (15 paid places, 1st $151). Free entry.
Deadline **2026-12-07 04:00 CST**. 11,669 submissions (2026-12-06).

## What it does

`main.py` (Python 3.13, stdlib only) reads one snapshot
(`/input/<id>.in`) and writes a ranked shortlist of at most 10 game ids
(`/output/<id>.out`). Deterministic, no network, no clock, ~0.1 s per run
(cap 2 s).

Method (see `../analysis.md` for the full analysis and validation):

- **Week kind from platform drift** — median log slope of established
  games (≥25,000 visits), share of them growing, total-visits ratio.
  Three votes call a no-breakout week (empty list); otherwise viral /
  normal / quiet.
- **Per game** — robust log-linear fit of the 14 daily counts (spike days
  with residual > +0.7 dropped and refit), recent level from the fit,
  retention quality from favorites ratio + session length. A decaying-spike
  correction for older games whose peak faded. Projected 30-day visits
  scored as log((visits + future) / 100,000).
- **Young games (age ≤ 4)** have too little history to trust a slope:
  scored on level × quality with a week-kind prior growth rate.
- **Games aged ≥ 60 never broke out** in the practice set: excluded.
- **List length matches the week kind** (viral 10, normal 6, quiet 2,
  none 0): extra picks dilute the DCG score.

## Validation (official checker, 2026-12-06)

All 13 public examples pass the 0.4 bar; ex1 scores 1.0. Practice weeks:

| week | kind | score |
|---|---|---|
| p01–p03 | quiet | 0.613 / 0.613 / 0.765 |
| p04–p06 | normal | 0.611 / 0.611 / 0.634 |
| p07–p09 | viral | 0.652 / 0.801 / 0.826 |
| p10–p12 | none | 1.000 (empty list) |

Leave-one-week-out on the same rule: 0.2 bar 9/9, 0.4 bar 9/9,
0.6 bar 8/9, no-breakout weeks 3/3 empty. Hidden-set expectation
roughly 86–96 / 100 (conservative 80+).

## Still needed before submitting (NOT done)

1. **GitHub repository** for this entry (public, created after the
   competition opened, OSI license at the submitted commit, `main.py` at
   the root).
2. **Transcript bundle** of the sessions that built the entry.
3. **Solana payout wallet + signed entry message** (user step).
