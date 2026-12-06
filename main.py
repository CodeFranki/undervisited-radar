#!/usr/bin/env python3
"""Undervisited Radar entry for make.fun (u-janzen-madsen-2-...-3384a9d4).

Reads one Roblox snapshot (/input/<id>.in) and writes a ranked shortlist
of at most 10 game ids (/output/<id>.out) expected to pass 100,000 visits
within 30 days. Pure stdlib, deterministic, no network, no clock.

Method (fitted and leave-one-week-out validated on the 12 public practice
weeks in the kit):
- Week kind from platform drift: established games' median log slope,
  share of established games growing, and total-visits ratio. Three votes
  call a no-breakout week (empty list); otherwise viral / normal / quiet.
- Per game: robust log-linear fit of the 14 daily counts (spike days with
  residual > +0.7 dropped, refit), recent level from the fit, retention
  quality from favorites ratio + session length. A decaying-spike
  correction for older games whose peak faded. Projected 30-day visits
  scored as log((visits + future) / 100000).
- Young games (age <= 4) have too little history to trust a slope: score
  them on level x quality with a week-kind prior growth rate instead.
- Games aged >= 60 never broke out in the practice set: excluded.
- List length matches the expected breakout count of the week kind
  (viral 10, normal 6, quiet 2, none 0): extra picks dilute the score.
"""
import json
import math
import os
import statistics
import sys

HORIZON = 30
R_CAP = 0.18
R_FLOOR = -0.05
LIST_BY_KIND = {"viral": 10, "normal": 6, "quiet": 2, "none": 0}


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def ols(xs, ys):
    """Least-squares slope/intercept of ys on xs. Returns (slope, intercept)."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, my
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return b, my - b * mx


def robust_log_fit(daily):
    """Robust log-linear fit of daily counts. Returns (r, level) where r is
    the per-day log growth and level the fitted value at the last day.
    Spike days (residual > +0.7) are dropped and the fit redone."""
    pts = [(i, math.log(v)) for i, v in enumerate(daily) if v > 0]
    if len(pts) < 2:
        level = pts[0][1] if pts else 0.0
        return 0.0, math.exp(level) if pts else 0.0
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    b, a = ols(xs, ys)
    kept = [(x, y) for x, y in pts if y - (a + b * x) <= 0.7]
    if len(kept) >= 2:
        b, a = ols([p[0] for p in kept], [p[1] for p in kept])
    last = len(daily) - 1
    return b, math.exp(a + b * last)


def plain_log_slope(daily):
    """Plain OLS slope of log(daily + 1) on day index (zeros included)."""
    xs = list(range(len(daily)))
    ys = [math.log(v + 1) for v in daily]
    b, _ = ols(xs, ys)
    return b


def week_kind(games):
    """Classify the week from platform drift. Returns viral/normal/quiet/none."""
    n_days = max((len(g.get("daily_visits") or []) for g in games), default=0)
    if n_days == 0:
        return "quiet"
    tot = [0.0] * n_days
    for g in games:
        d = g.get("daily_visits") or []
        for i, v in enumerate(d):
            tot[i] += v
    slope_tot = plain_log_slope(tot)
    half = n_days // 2
    first = sum(tot[:half]) or 1.0
    tot_ratio = sum(tot[half:]) / first
    est_slopes = [plain_log_slope(g["daily_visits"]) for g in games
                  if g.get("visits", 0) >= 25000 and g.get("daily_visits")]
    if est_slopes:
        med_est = statistics.median(est_slopes)
        frac_pos = sum(1 for s in est_slopes if s > 0.02) / len(est_slopes)
    else:
        med_est, frac_pos = 0.0, 0.0
    none_votes = (1 if slope_tot < 0.010 else 0) \
        + (1 if med_est < -0.015 else 0) \
        + (1 if tot_ratio < 1.07 else 0)
    if none_votes >= 2:
        return "none"
    if med_est > 0.015 or frac_pos > 0.4:
        return "viral"
    if med_est > -0.002:
        return "normal"
    return "quiet"


def future_visits(level, r_eff):
    """Sum of expected daily visits over the next HORIZON days."""
    if r_eff > 0.005:
        return level * sum(math.exp(r_eff * t) for t in range(1, HORIZON + 1))
    return level * HORIZON * max(0.3, 1.0 + 15.0 * r_eff)


def score_game(g, kind):
    """log((visits + projected 30-day visits) / 100000). Higher = likelier."""
    daily = g.get("daily_visits") or []
    visits = g.get("visits", 0) or 0
    age = g.get("days_since_release", 1) or 1
    if age >= 60:
        return -99.0
    favr = (g.get("favorites", 0) or 0) / visits if visits else 0.0
    qf = clamp((favr - 0.02) / 0.08, 0.0, 1.0)
    qs = clamp(((g.get("avg_session_min", 0) or 0) - 5.0) / 20.0, 0.0, 1.0)
    q = (qf + qs) / 2.0
    if age <= 4:
        nz = [v for v in daily if v > 0]
        level_y = min(statistics.median(nz), 1200.0) if nz else 0.0
        if age == 1:
            prior = {"viral": 0.15, "normal": 0.08, "quiet": 0.05, "none": 0.05}[kind]
        else:
            prior = {"viral": 0.12, "normal": 0.08, "quiet": 0.05, "none": 0.05}[kind]
        r_eff = min(prior * (0.5 + 0.5 * q), R_CAP)
        fut = future_visits(level_y, r_eff)
        return math.log((visits + fut) / 100000.0)
    r, level = robust_log_fit(daily)
    # Decaying-spike correction: peak early, far above what came before,
    # and the last days well below the peak -> trust the recent level only.
    if daily:
        mx = max(daily)
        imax = daily.index(mx)
        if imax <= 10 and imax > 0:
            pre = daily[:imax]
            med_pre = statistics.median(pre) if pre else 0.0
            last3 = sum(daily[-3:]) / min(3, len(daily))
            if mx > 3.0 * max(med_pre, 1.0) and last3 < 0.6 * mx:
                level = statistics.median(daily[-3:])
                r = min(r, 0.0)
    r_eff = clamp(r * (0.3 + 0.7 * q), R_FLOOR, R_CAP)
    fut = future_visits(level, r_eff)
    return math.log((visits + fut) / 100000.0)


def rank(snapshot):
    games = snapshot.get("games") or []
    kind = week_kind(games)
    k = LIST_BY_KIND[kind]
    if k == 0:
        return []
    scored = []
    for g in games:
        if (g.get("visits", 0) or 0) >= 25000:
            continue
        scored.append((score_game(g, kind), str(g["id"])))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [gid for _, gid in scored[:k]]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    if len(sys.argv) > 1:  # local test: main.py <input-file> [output-file]
        in_path = sys.argv[1]
        out_path = sys.argv[2] if len(sys.argv) > 2 else None
    else:
        names = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
        if not names:
            return
        in_path = os.path.join(in_dir, names[0])
        out_path = None
    case_id = os.path.splitext(os.path.basename(in_path))[0]
    if out_path is None:
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, case_id + ".out")
    with open(in_path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"ranked": rank(snapshot)}, f)
        f.write("\n")


if __name__ == "__main__":
    main()
