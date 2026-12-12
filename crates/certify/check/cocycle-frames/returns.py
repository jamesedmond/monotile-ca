#!/usr/bin/env python3
"""Displacements of a recorded flight between visits to the same situation, against the lane theorem.

Stated before running. Claim: between two visits to the same situation, n generations apart, a
flight in the closed set is a closed walk on the certificate graph, a sum of cycles, so its mean
displacement per generation has its along and across components within the four extremes that
`certify cocycle --exact` prints, and the heading of its displacement lies in the printed interval.
A displacement between different situations need not. Kill condition: one pair of visits to one
situation with a component outside the extremes (tolerance 1e-6 along, 1e-7 across: the printed
decimals), or, for the hat files, outside the cone spanned by A+B and A in exact arithmetic.

    python3 returns.py [certificate name or path to a certificate .json ...]     (from the repository root)

Needs target/release/certify for the printed extremes. Reads the flight from the file's `observed`
list of transition indices.
"""
import glob
import json
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cocycle_frames as cf  # noqa: E402


def cross(x, y):          # 4 Im(conj(x) y) as p + q sqrt 3
    return cf.qsub(cf.qmul(cf.re2(x), cf.im2(y)), cf.qmul(cf.im2(x), cf.re2(y)))


def heading(v):
    return math.degrees(math.atan2(v[1], v[0])) % 360


def printed(path):
    out = subprocess.run(["target/release/certify", "cocycle", path, "--exact"], capture_output=True, text=True).stdout
    h = float(re.search(r"reference cycle: length \d+, displacement [\d.]+ units, heading ([\d.]+)", out).group(1))
    lo, hi = map(float, re.search(r"cycle means along heading: min ([-\d.]+), max ([-\d.]+)", out).groups())
    plo, phi = map(float, re.search(r"cycle means perpendicular: min ([-\d.]+), max ([-\d.]+)", out).groups())
    w = re.search(r"rigorous heading window: \[([\d.]+)°, ([\d.]+)°\]", out)
    return h, lo, hi, plo, phi, float(w.group(1)), float(w.group(2))


def run(arg):
    path = arg if arg.endswith(".json") else cf.CERTS + arg + ".json"
    name = path.split("/")[-1][:-5]
    d = json.load(open(path))
    obs = d.get("observed") or []
    if not obs:
        print(f"{name}: no recorded flight")
        return 0
    saved, cf.CERTS = cf.CERTS, ""
    n, edges, _, _, _ = cf.load(path[:-5])
    cf.CERTS = saved
    assert len(edges) == len(d["transitions"])
    h, lo, hi, plo, phi, wlo, whi = printed(path)
    u = (math.cos(math.radians(h)), math.sin(math.radians(h)))
    states, pos = [edges[obs[0]][0]], [(0, 0, 0, 0)]
    for t in obs:
        a, b, z = edges[t]
        assert a == states[-1], "the recorded flight is not a walk"
        states.append(b)
        pos.append(cf.zadd(pos[-1], z))
    fl = [cf.to_float(p) for p in pos]
    hat = d["family"].lower().startswith("hat")
    if hat:
        j = cf.frame_of(n, edges, cf.A)
        VA, VAB = cf.zmul(cf.A, cf.zpow(j)), cf.zmul(cf.zadd(cf.A, cf.B), cf.zpow(j))

    def components(i, k):
        dx, dy = fl[k][0] - fl[i][0], fl[k][1] - fl[i][1]
        return (dx * u[0] + dy * u[1]) / (k - i), (-dx * u[1] + dy * u[0]) / (k - i), heading((dx, dy))

    def inside(i, k):
        al, ac, _ = components(i, k)
        return lo - 1e-6 <= al <= hi + 1e-6 and plo - 1e-7 <= ac <= phi + 1e-7

    where = {}
    for i, s in enumerate(states):
        where.setdefault(s, []).append(i)
    pairs = bad = badcone = 0
    hmin, hmax, almin, shortest = 1e9, -1e9, 1e9, 10 ** 9
    for idx in where.values():
        for x in range(len(idx)):
            for y in range(x + 1, len(idx)):
                i, k = idx[x], idx[y]
                pairs += 1
                al, ac, hd = components(i, k)
                hmin, hmax, almin, shortest = min(hmin, hd), max(hmax, hd), min(almin, al), min(shortest, k - i)
                bad += not inside(i, k)
                if hat:
                    D = tuple(p - q for p, q in zip(pos[k], pos[i]))
                    badcone += not (cf.sign(cross(VAB, D)) >= 0 and cf.sign(cross(D, VA)) >= 0)
    other = out = 0
    for i in range(len(pos)):
        for k in range(i + 26, len(pos)):
            if states[i] != states[k]:
                other += 1
                out += not inside(i, k)
    al, ac, hd = components(0, len(obs))
    # side-to-side movement of the centre: residuals from the least-squares line through the path
    mx, my = sum(p[0] for p in fl) / len(fl), sum(p[1] for p in fl) / len(fl)
    sxx = sum((p[0] - mx) ** 2 for p in fl)
    syy = sum((p[1] - my) ** 2 for p in fl)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in fl)
    th = 0.5 * math.atan2(2 * sxy, sxx - syy)
    side = [-(p[0] - mx) * math.sin(th) + (p[1] - my) * math.cos(th) for p in fl]
    print(f"{name}: flight of {len(obs)} transitions over {len(where)} situations; printed interval [{wlo:.4f}, {whi:.4f}], "
          f"along [{lo:.6f}, {hi:.6f}]")
    print(f"   visits to one situation: {pairs} pairs, {bad} outside the printed extremes"
          + (f", {badcone} outside the exact cone" if hat else "")
          + (f"; headings {hmin:.4f} to {hmax:.4f}, least advance {almin:.6f} per generation, shortest return {shortest}" if pairs else ""))
    print(f"   different situations at least 26 generations apart: {other} pairs, {out} outside ({100 * out / max(other, 1):.0f}%); "
          f"centre within {max(side) - min(side):.2f} units across the fitted line of the path")
    print(f"   first to last generation: situations {states[0]} -> {states[-1]}, heading {hd:.4f}, "
          f"{'inside' if wlo <= hd <= whi else 'OUTSIDE'} the interval")
    return bad + (badcone if hat else 0)


def main():
    args = sys.argv[1:] or sorted(f.split("/")[-1][:-5] for f in glob.glob(cf.CERTS + "*-k4-R*.json"))
    failures = sum(run(a) for a in args)
    print("RESULT:", "every pair of visits to one situation is inside" if failures == 0 else f"{failures} PAIRS OUTSIDE")
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
