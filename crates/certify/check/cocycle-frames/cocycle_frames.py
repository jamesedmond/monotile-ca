#!/usr/bin/env python3
"""Cocycle bounds of several certificates taken along one common reference direction, exactly.

`certify cocycle` bounds the mean displacement of every cycle along and across the direction of a
reference cycle, the first cycle its search reaches. For Trevorrow's worm that cycle is A+B (42
generations); for hat A and the other hat objects it is A (26 generations). The printed bounds are
therefore taken in frames 0.1189 degrees apart, and differ in the sixth digit.

This program recomputes the four extremes (minimum and maximum cycle mean along, and across) for
each certificate along A, and again along A+B, in exact arithmetic, and compares them between
certificates. It shares no code with certify: it reads the certificate files (states, transitions
with a rotation index and a decimal offset), recovers each offset as an element of Z[zeta_12],
rotates it into a common frame by a breadth-first assignment of orientations, and runs Karp's
minimum-mean-cycle algorithm on weights in Z + Z sqrt(3).

The claim and its kill condition, stated before the first run: the worm's
bounds are hat A's when both are taken along the same reference vector. Killed if any of the four
extremes along A differs between the two certificates, or any of the four along A+B.

    python3 cocycle_frames.py [certificate names ...]        (from the repository root)
"""
import json
import math
import sys
from collections import deque
from math import gcd

CERTS = "results/certificates/"
DEFAULT = ["hat-A-s21-k4-R9", "hat-worms-trevorrow-k4-R9", "hat-wake-gabbay-k4-R9", "hat-s33-k4-R9",
           "hat-B-s22-k4-R10", "hat-A-lane345-capture-k4-R9", "hat-C-s23-lane105-k4-R11",
           "hat-C-s23-lane345a-k4-R11", "hat-C-s23-lane345b-k4-R11"]
S3 = math.sqrt(3.0)
A = (16, 0, 46, 0)      # 16 + 46 zeta^2, in the plane (39, 23 sqrt 3)
B = (10, 0, 28, 0)      # 10 + 28 zeta^2, in the plane (24, 14 sqrt 3)
SEARCH = 2000           # coefficient range searched when an offset is recovered


# ---- Z[zeta], zeta = exp(i pi / 6), basis 1, zeta, zeta^2, zeta^3, zeta^4 = zeta^2 - 1

def zmul(x, y):
    p = [0] * 7
    for i in range(4):
        for j in range(4):
            p[i + j] += x[i] * y[j]
    c6, c5, c4 = p[6], p[5], p[4]
    return (p[0] - c4 - c6, p[1] - c5, p[2] + c4, p[3] + c5)


def zpow(k):
    z = (1, 0, 0, 0)
    for _ in range(k % 12):
        z = zmul(z, (0, 1, 0, 0))
    return z


def zadd(x, y):
    return tuple(a + b for a, b in zip(x, y))


def re2(z):             # twice the real part, as (p, q) meaning p + q sqrt 3
    return (2 * z[0] + z[2], z[1])


def im2(z):             # twice the imaginary part
    return (z[1] + 2 * z[3], z[2])


def to_float(z):
    r, i = re2(z), im2(z)
    return ((r[0] + r[1] * S3) / 2, (i[0] + i[1] * S3) / 2)


# ---- p + q sqrt 3 with integer p, q

def sign(v):
    p, q = v
    if q == 0:
        return (p > 0) - (p < 0)
    if p == 0:
        return (q > 0) - (q < 0)
    if p > 0 and q > 0:
        return 1
    if p < 0 and q < 0:
        return -1
    d = p * p - 3 * q * q
    s = (d > 0) - (d < 0)
    return s if p > 0 else -s


def qmul(x, y):
    return (x[0] * y[0] + 3 * x[1] * y[1], x[0] * y[1] + x[1] * y[0])


def qadd(x, y):
    return (x[0] + y[0], x[1] + y[1])


def qsub(x, y):
    return (x[0] - y[0], x[1] - y[1])


def qneg(x):
    return (-x[0], -x[1])


# ---- reading a certificate

def half_from_float(x):
    """All (a, b) with |b| <= SEARCH and |2x - a - b sqrt 3| < 1e-6; exactly one is required."""
    found = []
    for b in range(-SEARCH, SEARCH + 1):
        r = 2 * x - b * S3
        a = round(r)
        if abs(r - a) < 1e-6:
            found.append((a, b))
    if len(found) != 1:
        raise SystemExit(f"offset {x!r}: {len(found)} candidates {found[:4]}")
    return found[0]


def zeta_from_float(v):
    a, b = half_from_float(v[0])
    c, d = half_from_float(v[1])
    assert (a - d) % 2 == 0 and (c - b) % 2 == 0, v
    z = ((a - d) // 2, b, d, (c - b) // 2)
    f = to_float(z)
    assert abs(f[0] - v[0]) < 1e-7 and abs(f[1] - v[1]) < 1e-7, (v, f)
    return z


def load(name):
    d = json.load(open(CERTS + name + ".json"))
    n = len(d["states"])
    raw = [(t["from"], t["to"], t["rot"] % 12, t["offset"]) for t in d["transitions"] if t["to"] is not None]
    adj = [[] for _ in range(n)]
    for a, b, r, _ in raw:
        adj[a].append((b, r))
    theta = [None] * n
    theta[0] = 0
    queue = deque([0])
    while queue:
        a = queue.popleft()
        for b, r in adj[a]:
            t = (theta[a] + r) % 12
            if theta[b] is None:
                theta[b] = t
                queue.append(b)
            elif theta[b] != t:
                raise SystemExit(f"{name}: a cycle rotates")
    assert all(t is not None for t in theta), "not every state is reached from state 0"
    cache, edges, biggest = {}, [], 0
    for a, b, r, o in raw:
        key = (o[0], o[1])
        if key not in cache:
            cache[key] = zeta_from_float(o)
            biggest = max(biggest, max(abs(c) for c in cache[key]))
        edges.append((a, b, zmul(cache[key], zpow(theta[a]))))
    return n, edges, sum(1 for e in raw if e[2]), len(cache), biggest


# ---- Karp's algorithm on weights p + q sqrt 3; a mean is ((p, q), m) meaning (p + q sqrt 3) / m

def less(x, y):
    return sign(qsub(x, y)) < 0


def mean_less(x, y):
    (px, mx), (py, my) = x, y
    return sign((px[0] * my - py[0] * mx, px[1] * my - py[1] * mx)) < 0


def karp_min(n, edges):
    D = [[None] * n for _ in range(n + 1)]
    D[0][0] = (0, 0)
    for k in range(1, n + 1):
        prev, cur = D[k - 1], D[k]
        for a, b, w in edges:
            if prev[a] is None:
                continue
            v = qadd(prev[a], w)
            if cur[b] is None or less(v, cur[b]):
                cur[b] = v
    best = None
    for v in range(n):
        if D[n][v] is None:
            continue
        worst = None
        for k in range(n):
            if D[k][v] is None:
                continue
            m = (qsub(D[n][v], D[k][v]), n - k)
            if worst is None or mean_less(worst, m):
                worst = m
        if best is None or mean_less(worst, best):
            best = worst
    (p, q), m = best
    g = gcd(gcd(abs(p), abs(q)), m)
    return ((p // g, q // g), m // g)


def extremes(n, edges, V):
    """Minimum and maximum cycle mean of Re(z conj V) and of Im(z conj V), each times 4."""
    rv, iv = re2(V), im2(V)
    along = [(a, b, qadd(qmul(re2(z), rv), qmul(im2(z), iv))) for a, b, z in edges]
    across = [(a, b, qsub(qmul(im2(z), rv), qmul(re2(z), iv))) for a, b, z in edges]

    def both(ws):
        lo = karp_min(n, ws)
        hi = karp_min(n, [(a, b, qneg(w)) for a, b, w in ws])
        return lo, (qneg(hi[0]), hi[1])

    return both(along) + both(across)


def as_float(mean, V):
    (p, q), m = mean
    f = to_float(V)
    return (p + q * S3) / m / 4 / math.hypot(*f)


def frame_of(n, edges, V0):
    """The rotation j (multiples of 30 degrees) of the frame in which the object flies along V0:
    the j whose direction V0 zeta^j has the largest mean projection of the edge translations.
    A floating-point choice; main() then requires every cycle to advance along it, exactly."""
    scores = []
    for j in range(12):
        f = to_float(zmul(V0, zpow(j)))
        h = math.hypot(*f)
        total = 0.0
        for _, _, z in edges:
            t = to_float(z)
            total += (t[0] * f[0] + t[1] * f[1]) / h
        scores.append((total / len(edges), j))
    return max(scores)[1]


def main():
    names = sys.argv[1:] or DEFAULT
    AB = zadd(A, B)
    results = {}
    for name in names:
        n, edges, nrot, distinct, biggest = load(name)
        j = frame_of(n, edges, A)
        print(f"{name}: {n} states, {len(edges)} transitions ({nrot} with a nonzero rotation index); "
              f"{distinct} distinct offsets recovered, each the only candidate with |b| <= {SEARCH}, "
              f"largest coefficient {biggest}; frame {30 * j} degrees")
        for label, V0 in (("A", A), ("A+B", AB)):
            V = zmul(V0, zpow(j))
            ex = extremes(n, edges, V)
            assert sign(ex[0][0]) > 0, "a cycle does not advance along the reference vector"
            results[(name, label)] = ex
            fl = [as_float(m, V) for m in ex]
            print(f"   along {label:3s}: along [{fl[0]:.6f}, {fl[1]:.6f}]  across [{fl[2]:.9f}, {fl[3]:.9f}]"
                  f"   exact {ex}")
    base = names[0]
    ok = True
    for label in ("A", "A+B"):
        for name in names[1:]:
            same = results[(name, label)] == results[(base, label)]
            ok &= same
            print(f"extremes along {label:3s}: {name} {'EQUAL TO' if same else 'DIFFER FROM'} {base}")
    print("RESULT:", "all certificates have the same four extremes in each frame" if ok else "DIFFERENCES FOUND")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
