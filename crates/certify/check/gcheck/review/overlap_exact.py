#!/usr/bin/env python3
"""Reviewer's exact look at the conclusion, independent of t1check's diagrams and of gcheck's scan.

For every refined metatile type and each level 1..N:
  - list the tile addresses of the level-fold supertile; find accepted partners with R alone;
  - DEVELOP the patch: place the first tile at the identity and every other tile by the gluing gamma
    across an accepted pair (breadth first), using only the base polygons of the library's JSON;
  - check every accepted pair against the developed placements (no holonomy);
  - test every pair of tiles whose bounding boxes meet for overlapping interiors, EXACTLY
    (integer arithmetic in Z[zeta_12]; no sampling, no tolerance in the decision).

Two simple polygons P != Q have overlapping interiors iff (a) two edges cross properly, or (b) a vertex of
one is strictly inside the other, or (c) at a vertex of one that lies on the boundary of the other the two
open interior sectors meet. All directions are multiples of 30 degrees, so (c) is integer arithmetic.

usage: overlap_exact.py DATADIR (hat|spectre) N [--corrupt]
"""
import json
import sys
from collections import deque, defaultdict

try:
    import tomllib as tomli
except ImportError:
    import tomli

import indep

# ------------------------------------------------------------ Z[zeta_12], 4 integer coefficients


def zmul(u, v):
    p = [0] * 7
    for i, a in enumerate(u):
        if a:
            for j, b in enumerate(v):
                p[i + j] += a * b
    for k in (6, 5, 4):  # zeta^k = zeta^(k-2) - zeta^(k-4)
        c = p[k]
        p[k] = 0
        p[k - 2] += c
        p[k - 4] -= c
    return (p[0], p[1], p[2], p[3])


ZP = [(1, 0, 0, 0)]
for _ in range(11):
    ZP.append(zmul(ZP[-1], (0, 1, 0, 0)))
assert zmul(ZP[11], (0, 1, 0, 0)) == (1, 0, 0, 0)


def zadd(u, v):
    return (u[0] + v[0], u[1] + v[1], u[2] + v[2], u[3] + v[3])


def zsub(u, v):
    return (u[0] - v[0], u[1] - v[1], u[2] - v[2], u[3] - v[3])


def xy(c):
    """twice the coordinates, each as (a, b) = a + b sqrt 3"""
    return (2 * c[0] + c[2], c[1], c[1] + 2 * c[3], c[2])


def sgn3(a, b):
    """sign of a + b sqrt 3"""
    if a == 0 and b == 0:
        return 0
    if a >= 0 and b >= 0:
        return 1
    if a <= 0 and b <= 0:
        return -1
    big = a * a > 3 * b * b
    return (1 if big else -1) if a > 0 else (-1 if big else 1)


def cross_sign(o, p, q):
    """sign of (p - o) x (q - o); points are xy-quadruples"""
    ux_a, ux_b, uy_a, uy_b = p[0] - o[0], p[1] - o[1], p[2] - o[2], p[3] - o[3]
    vx_a, vx_b, vy_a, vy_b = q[0] - o[0], q[1] - o[1], q[2] - o[2], q[3] - o[3]
    # ux*vy - uy*vx
    a = (ux_a * vy_a + 3 * ux_b * vy_b) - (uy_a * vx_a + 3 * uy_b * vx_b)
    b = (ux_a * vy_b + ux_b * vy_a) - (uy_a * vx_b + uy_b * vx_a)
    return sgn3(a, b)


def dot_sign(o, p, q):
    ux_a, ux_b, uy_a, uy_b = p[0] - o[0], p[1] - o[1], p[2] - o[2], p[3] - o[3]
    vx_a, vx_b, vy_a, vy_b = q[0] - o[0], q[1] - o[1], q[2] - o[2], q[3] - o[3]
    a = (ux_a * vx_a + 3 * ux_b * vx_b) + (uy_a * vy_a + 3 * uy_b * vy_b)
    b = (ux_a * vx_b + ux_b * vx_a) + (uy_a * vy_b + uy_b * vy_a)
    return sgn3(a, b)


def ycmp(p, q):
    return sgn3(p[2] - q[2], p[3] - q[3])


R3 = 3 ** 0.5


def fl(p):
    return ((p[0] + p[1] * R3) / 2, (p[2] + p[3] * R3) / 2)


# ------------------------------------------------------------ base polygons from the JSON


def protos(datadir, fam):
    g = json.load(open(f"{datadir}/{fam}-geom.json"))
    n = g["rotation_order"]
    step = 12 // n
    L = g["layers"][g["base_layer"]]
    assert L["rotation"]["coefficients"][:2] == [0, 1] and not any(L["rotation"]["coefficients"][2:])
    vec = {}
    for e, d in L["edgevectors"].items():
        acc = (0, 0, 0, 0)
        for k, c in enumerate(d["coefficients"]):
            acc = zadd(acc, tuple(c * x for x in ZP[(step * k) % 12]))
        f = fl(xy(acc))
        assert abs(complex(*f) - complex(*d["float"])) < 1e-9
        vec[e] = acc
    out = {}
    for t in L["tiles"]:
        pts, pos = [], (0, 0, 0, 0)
        for ed in g["tiles"][t]["outline"]:
            pts.append(pos)
            pos = zadd(pos, zmul(vec[ed["type"]], ZP[(step * ed["rotation"]) % 12]))
        assert pos == (0, 0, 0, 0)
        # direction of each edge in units of 30 degrees, exactly
        dirs = []
        for j in range(len(pts)):
            d = zsub(pts[(j + 1) % len(pts)], pts[j])
            k = [k for k in range(12) if cross_sign((0, 0, 0, 0), xy(ZP[k]), xy(d)) == 0 and dot_sign((0, 0, 0, 0), xy(ZP[k]), xy(d)) > 0]
            assert len(k) == 1, (t, j)
            dirs.append(k[0])
        angles = [(6 - ((dirs[j] - dirs[j - 1] + 6) % 12 - 6)) for j in range(len(pts))]
        out[t] = (pts, dirs, angles)
    return out


def gamma(P, t0, e, u0, f):
    X, Y = P[t0][0], P[u0][0]
    want = zsub(X[e], X[(e + 1) % len(X)])
    have = zsub(Y[(f + 1) % len(Y)], Y[f])
    rs = [r for r in range(12) if zmul(ZP[r], have) == want]
    if len(rs) != 1:
        return None
    r = rs[0]
    return (r, zsub(X[(e + 1) % len(X)], zmul(ZP[r], Y[f])))


def compose(p, q):
    return ((p[0] + q[0]) % 12, zadd(zmul(ZP[p[0]], q[1]), p[1]))


# ------------------------------------------------------------ exact overlap of two placed tiles


class Placed:
    __slots__ = ("pts", "dirs", "ang", "fp", "box", "key")

    def __init__(self, proto, place):
        pts0, dirs0, ang = proto
        r, o = place
        z = ZP[r]
        self.pts = [xy(zadd(o, zmul(z, p))) for p in pts0]
        self.dirs = [(d + r) % 12 for d in dirs0]
        self.ang = ang
        self.fp = [fl(p) for p in self.pts]
        xs = [p[0] for p in self.fp]
        ys = [p[1] for p in self.fp]
        self.box = (min(xs), max(xs), min(ys), max(ys))
        self.key = frozenset(self.pts)


def locate(poly, p):
    """('in' | 'out' | ('vertex', j) | ('edge', j)) for point p against simple polygon poly, exactly."""
    pts = poly.pts
    m = len(pts)
    for j in range(m):
        if pts[j] == p:
            return ("vertex", j)
    for j in range(m):
        a, b = pts[j], pts[(j + 1) % m]
        if cross_sign(a, b, p) == 0 and dot_sign(p, a, b) < 0:
            return ("edge", j)
    wn = 0
    for j in range(m):
        a, b = pts[j], pts[(j + 1) % m]
        if ycmp(a, p) <= 0:
            if ycmp(b, p) > 0 and cross_sign(a, b, p) > 0:
                wn += 1
        elif ycmp(b, p) <= 0 and cross_sign(a, b, p) < 0:
            wn -= 1
    return "in" if wn != 0 else "out"


def sectors_meet(s1, w1, s2, w2):
    for h2 in range(1, 24, 2):  # half-integer directions, doubled
        if (h2 - 2 * s1) % 24 < 2 * w1 and (h2 - 2 * s2) % 24 < 2 * w2:
            return True
    return False


def overlap(P, Q):
    if P.key == Q.key:
        return "identical"
    m, n = len(P.pts), len(Q.pts)
    # (a) proper crossings
    for i in range(m):
        a, b = P.pts[i], P.pts[(i + 1) % m]
        fa, fb = P.fp[i], P.fp[(i + 1) % m]
        lo_x, hi_x, lo_y, hi_y = min(fa[0], fb[0]) - 1e-6, max(fa[0], fb[0]) + 1e-6, min(fa[1], fb[1]) - 1e-6, max(fa[1], fb[1]) + 1e-6
        for j in range(n):
            fc, fd = Q.fp[j], Q.fp[(j + 1) % n]
            if max(fc[0], fd[0]) < lo_x or min(fc[0], fd[0]) > hi_x or max(fc[1], fd[1]) < lo_y or min(fc[1], fd[1]) > hi_y:
                continue
            c, d = Q.pts[j], Q.pts[(j + 1) % n]
            if cross_sign(a, b, c) * cross_sign(a, b, d) < 0 and cross_sign(c, d, a) * cross_sign(c, d, b) < 0:
                return "edges cross"
    # (b), (c)
    for A, B in ((P, Q), (Q, P)):
        for j, p in enumerate(A.pts):
            if not (B.box[0] - 1e-6 <= A.fp[j][0] <= B.box[1] + 1e-6 and B.box[2] - 1e-6 <= A.fp[j][1] <= B.box[3] + 1e-6):
                continue
            where = locate(B, p)
            if where == "in":
                return "vertex inside"
            if where == "out":
                continue
            s1, w1 = A.dirs[j], A.ang[j]
            if where[0] == "vertex":
                s2, w2 = B.dirs[where[1]], B.ang[where[1]]
            else:
                s2, w2 = B.dirs[where[1]], 6
            if sectors_meet(s1, w1, s2, w2):
                return "sectors meet"
    return None


# ------------------------------------------------------------ main


def main():
    datadir, fam, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
    corrupt = "--corrupt" in sys.argv
    start, F, R = indep.load_R(f"{datadir}/{fam}-recogniser.toml")
    Rb = indep.by_first(R)
    fine = tomli.load(open(f"{datadir}/{fam}-cs-fine.toml", "rb"))
    base = fine["base_layer"]
    meta = fine["layers"][base]["parent"]
    bk, mk = fine["layers"][base]["subtiles"], fine["layers"][meta]["subtiles"]
    P = protos(datadir, fam)
    for t in P:
        print(f"  {t}: angles {P[t][2]}")
    for level in range(1, N + 1):
        tot = dict(tiles=0, pairs=0, holonomy=0, unplaced=0, candidates=0, overlaps=0, touching=0)
        why = defaultdict(int)
        for top in sorted(mk):
            tiles = indep.tile_addresses(top, level, bk, mk)
            partner = {}
            for t0, tail in tiles:
                for e in range(14):
                    acc = [bs for q, bs in indep.partners_R(start, F, Rb, t0, e, tail) if q in F]
                    if acc:
                        b = acc[0]
                        partner[((t0, tail), e)] = ((b[0][2], b[1:]), b[0][1])
            place = {tiles[0]: (0, (0, 0, 0, 0))}
            queue = deque([tiles[0]])
            while queue:
                a = queue.popleft()
                for e in range(14):
                    p = partner.get((a, e))
                    if p is None or p[0] in place:
                        continue
                    g = gamma(P, a[0], e, p[0][0], p[1])
                    assert g is not None
                    place[p[0]] = compose(place[a], g)
                    queue.append(p[0])
            tot["tiles"] += len(tiles)
            tot["unplaced"] += len(tiles) - len(place)
            for (a, e), (b, f) in partner.items():
                tot["pairs"] += 1
                g = gamma(P, a[0], e, b[0], f)
                if g is None or compose(place[a], g) != place[b]:
                    tot["holonomy"] += 1
            placed = [Placed(P[t[0]], place[t]) for t in tiles if t in place]
            if corrupt and len(placed) > 4:
                k = len(placed) // 2
                t = [t for t in tiles if t in place][k]
                r, o = place[t]
                placed[k] = Placed(P[t[0]], (r, zadd(o, (1, 0, 0, 0))))
            # candidate pairs by bounding box
            cell = 6.0
            buckets = defaultdict(list)
            for i, T in enumerate(placed):
                for gx in range(int(T.box[0] // cell), int(T.box[1] // cell) + 1):
                    for gy in range(int(T.box[2] // cell), int(T.box[3] // cell) + 1):
                        buckets[(gx, gy)].append(i)
            cand = set()
            for mem in buckets.values():
                for x in mem:
                    for y in mem:
                        if x < y:
                            A, B = placed[x], placed[y]
                            if A.box[0] <= B.box[1] + 1e-6 and B.box[0] <= A.box[1] + 1e-6 and A.box[2] <= B.box[3] + 1e-6 and B.box[2] <= A.box[3] + 1e-6:
                                cand.add((x, y))
            tot["candidates"] += len(cand)
            for x, y in cand:
                res = overlap(placed[x], placed[y])
                if res:
                    tot["overlaps"] += 1
                    why[res] += 1
        print(f"  level {level}: {tot}" + (f" {dict(why)}" if why else ""), flush=True)


if __name__ == "__main__":
    main()
