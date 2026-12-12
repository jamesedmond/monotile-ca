#!/usr/bin/env python3
"""Reviewer's independent implementation of the finite checks behind "the placed tiles do not overlap".

Imports nothing from gcheck / t1check / trcheck. Reads only the exported TOML / JSON files.

usage: indep.py DATADIR (hat|spectre) [--brute N]
"""
import json
import re
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction

try:
    import tomllib as tomli
except ImportError:
    import tomli

SYM = re.compile(r"\((edge|subtile) (\d+) of ([^)]+)\)")
NEST = {"hat": ("subtile", 4, "F0"), "spectre": ("subtile", 2, "Delta")}


def psym(s):
    m = SYM.fullmatch(s)
    assert m, s
    return (m.group(1), int(m.group(2)), m.group(3))


def sstr(s):
    return f"({s[0]} {s[1]} of {s[2]})"


# ---------------------------------------------------------------- loading


def load_R(path):
    rec = tomli.load(open(path, "rb"))
    R, F = {}, set()
    for q, d in rec["states"].items():
        q = int(q)
        if d.get("accepting"):
            F.add(q)
        R[q] = {}
        for s, dst in d.get("transitions", {}).items():
            a, b = s.split("):(")
            key = (psym(a + ")"), psym("(" + b))
            assert key not in R[q]
            R[q][key] = dst
    return rec["start"], F, R


def load_T(path):
    tr = tomli.load(open(path, "rb"))
    T, F = {}, set()
    for q, d in tr["states"].items():
        q = int(q)
        if d.get("accepting"):
            F.add(q)
        T[q] = {psym(a): (t["dest"], tuple(psym(o) for o in t["output"])) for a, t in d.get("transitions", {}).items()}
    return tr["start"], F, T


def by_first(R):
    """q -> a -> [(b, dst)]"""
    out = {}
    for q, m in R.items():
        d = defaultdict(list)
        for (a, b), dst in m.items():
            d[a].append((b, dst))
        out[q] = dict(d)
    return out


# ---------------------------------------------------------------- exact numbers a + b*sqrt(3)


class Q3:
    __slots__ = ("a", "b")

    def __init__(self, a=0, b=0):
        self.a, self.b = Fraction(a), Fraction(b)

    def __add__(self, o):
        return Q3(self.a + o.a, self.b + o.b)

    def __sub__(self, o):
        return Q3(self.a - o.a, self.b - o.b)

    def __neg__(self):
        return Q3(-self.a, -self.b)

    def __mul__(self, o):
        return Q3(self.a * o.a + 3 * self.b * o.b, self.a * o.b + self.b * o.a)

    def sign(self):
        a, b = self.a, self.b
        if a == 0 and b == 0:
            return 0
        if a >= 0 and b >= 0:
            return 1
        if a <= 0 and b <= 0:
            return -1
        # opposite signs: compare a^2 with 3 b^2
        big_a = a * a > 3 * b * b
        if a > 0:
            return 1 if big_a else -1
        return -1 if big_a else 1

    def __float__(self):
        return float(self.a) + float(self.b) * 3 ** 0.5

    def __eq__(self, o):
        return self.a == o.a and self.b == o.b

    def __hash__(self):
        return hash((self.a, self.b))


class C3:
    """complex number x + i y with x, y in Q(sqrt 3)"""
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x, self.y = x, y

    def __add__(self, o):
        return C3(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return C3(self.x - o.x, self.y - o.y)

    def __mul__(self, o):
        return C3(self.x * o.x - self.y * o.y, self.x * o.y + self.y * o.x)

    def __eq__(self, o):
        return self.x == o.x and self.y == o.y

    def __hash__(self):
        return hash((self.x, self.y))

    def __complex__(self):
        return complex(float(self.x), float(self.y))


Z12 = C3(Q3(0, Fraction(1, 2)), Q3(Fraction(1, 2), 0))  # exp(i pi/6) = sqrt3/2 + i/2
ONE = C3(Q3(1), Q3(0))


def zpow(k):
    out = ONE
    for _ in range(k % 12):
        out = out * Z12
    return out


def cross(u, v):
    return u.x * v.y - u.y * v.x


def dot(u, v):
    return u.x * v.x + u.y * v.y


def base_polygons(datadir, fam):
    """Exact vertices of each base tile, straight from the library's JSON: vertex j = start of edge j."""
    g = json.load(open(f"{datadir}/{fam}-geom.json"))
    n = g["rotation_order"]
    step = 12 // n  # one library rotation step in units of 30 degrees
    base = g["base_layer"]
    L = g["layers"][base]
    assert L["rotation"]["order"] == n and L["rotation"]["coefficients"][:2] == [0, 1] and not any(L["rotation"]["coefficients"][2:])
    zeta = zpow(step)  # the generator of the layer's ring, as exp(2 pi i / n)
    vec = {}
    for e, d in L["edgevectors"].items():
        acc, p = C3(Q3(0), Q3(0)), ONE
        for c in d["coefficients"]:
            acc = acc + C3(p.x * Q3(c), p.y * Q3(c))
            p = p * zeta
        fx, fy = d["float"]
        assert abs(complex(acc) - complex(fx, fy)) < 1e-9, (e, complex(acc), fx, fy)
        vec[e] = acc
    polys = {}
    for t in L["tiles"]:
        pts, pos = [], C3(Q3(0), Q3(0))
        for ed in g["tiles"][t]["outline"]:
            pts.append(pos)
            pos = pos + vec[ed["type"]] * zpow(step * ed["rotation"])
        assert pos == C3(Q3(0), Q3(0)), f"{t} outline does not close"
        polys[t] = pts
    return polys


def exact_angles(pts):
    """Interior angle at each vertex in units of 30 degrees, exactly; None where it is not a multiple of 30."""
    m = len(pts)
    edge = [pts[(j + 1) % m] - pts[j] for j in range(m)]
    out = []
    for j in range(m):
        inc, og = edge[j - 1], edge[j]
        found = None
        for k in range(-5, 7):  # turn of k*30 degrees, k in (-6, 6]; k = 6 would be a spike
            r = inc * zpow(k)
            if cross(r, og).sign() == 0 and dot(r, og).sign() > 0:
                found = k
        assert found is not None and found != 6, (j, found)
        out.append(6 - found)
    return out


def exact_simple(pts):
    """Exact test: anticlockwise, and no two non-adjacent edges share a point, no vertex repeated."""
    m = len(pts)
    area2 = Q3(0)
    for k in range(m):
        area2 = area2 + cross(pts[k], pts[(k + 1) % m])
    bad = []
    if area2.sign() <= 0:
        bad.append("not anticlockwise")
    if len(set(pts)) != m:
        bad.append("repeated vertex")

    def orient(a, b, c):
        return cross(b - a, c - a).sign()

    def on_seg(a, b, c):
        return orient(a, b, c) == 0 and dot(c - a, c - b).sign() <= 0

    for i in range(m):
        for j in range(i + 1, m):
            if j == i + 1 or (i == 0 and j == m - 1):
                continue
            p1, p2, p3, p4 = pts[i], pts[(i + 1) % m], pts[j], pts[(j + 1) % m]
            o1, o2, o3, o4 = orient(p1, p2, p3), orient(p1, p2, p4), orient(p3, p4, p1), orient(p3, p4, p2)
            hit = (o1 * o2 < 0 and o3 * o4 < 0) or on_seg(p1, p2, p3) or on_seg(p1, p2, p4) or on_seg(p3, p4, p1) or on_seg(p3, p4, p2)
            if hit:
                bad.append(("edges meet", i, j))
    return bad


# ---------------------------------------------------------------- (V)


def first_symbol_chains(start, Rb, alpha, walk=+1):
    """All chains of first symbols, cut where the angle first reaches or passes a full turn.

    A chain is tiles (type, corner): tile 0 with corner b0; tile i reached by a start transition on
    ((edge b_{i-1} of t_{i-1}), (edge f_i of t_i)), corner b_i = f_i + walk  (walk = +1 is the paper's
    convention). Returns list of (kind, tiles, fs, states) with kind in 'same', 'other', 'pass'.
    """
    out = []

    def rec(tiles, fs, states, theta):
        t_prev, b_prev = tiles[-1]
        for b, q in Rb[start].get(("edge", b_prev, t_prev), []):
            assert b[0] == "edge"
            f, t = b[1], b[2]
            n = len(alpha[t])
            if theta == 12:
                t0, b0 = tiles[0]
                same = t == t0 and (f + walk) % n == b0
                out.append(("same" if same else "other", tiles + [(t, None)], fs + [f], states + [q]))
                continue
            c = (f + walk) % n
            th = theta + alpha[t][c]
            if th > 12:
                out.append(("pass", tiles + [(t, c)], fs + [f], states + [q]))
            else:
                rec(tiles + [(t, c)], fs + [f], states + [q], th)

    for t0 in sorted(alpha):
        for b0 in range(len(alpha[t0])):
            rec([(t0, b0)], [], [], alpha[t0][b0])
    return out


def v_check(start, F, R, alpha, walk=+1):
    Rb = by_first(R)
    chains = first_symbol_chains(start, Rb, alpha, walk)
    kinds = Counter(c[0] for c in chains)
    violations = []
    accepted = {}  # chain index -> True
    total_states = 0
    for idx, (kind, tiles, fs, states) in enumerate(chains):
        k = len(states)
        eq0 = kind == "same"  # first symbols: same tile type (the edge is not part of the tile address)
        init = (tuple(states), eq0)
        seen = {init}
        queue = deque([init])
        while queue:
            qs, eq = queue.popleft()
            if all(q in F for q in qs):
                if kind == "pass":
                    violations.append(("passes a full turn", tiles, fs, qs))
                elif kind == "other":
                    violations.append(("full turn on another tile type or edge", tiles, fs, qs))
                elif not eq:
                    violations.append(("full turn on another address", tiles, fs, qs))
                else:
                    accepted[idx] = True
            # successors: symbols x_0..x_k with pair i reading (x_{i-1}, x_i)
            for x0 in Rb[qs[0]]:
                stack = [(0, x0, ())]
                while stack:
                    i, xprev, new = stack.pop()
                    if i == k:
                        nxt = (new, eq and xprev == x0)
                        if nxt not in seen:
                            seen.add(nxt)
                            queue.append(nxt)
                        continue
                    for b, dst in Rb[qs[i]].get(xprev, []):
                        stack.append((i + 1, b, new + (dst,)))
        total_states += len(seen)
    acc_chains = set()
    for idx in accepted:
        kind, tiles, fs, states = chains[idx]
        t0, b0 = tiles[0]
        acc_chains.add(((t0, b0),) + tuple((tiles[i + 1][0], fs[i]) for i in range(len(fs))))
    return kinds, total_states, acc_chains, violations


# ---------------------------------------------------------------- (E), (Sym), (Cn), (P), (Tot)


def e_check(Tacc, T, sigma):
    tried, never, noread, longest = 0, [], [], 0
    for q0 in sorted(T):
        if sigma not in T[q0]:
            continue
        tried += 1
        q, steps, seen = q0, 0, set()
        while q not in Tacc:
            if q in seen:
                never.append(q0)
                break
            seen.add(q)
            if sigma not in T[q]:
                noread.append(q0)
                break
            q = T[q][sigma][0]
            steps += 1
        else:
            longest = max(longest, steps)
    return tried, never, noread, longest


def sym_check(start, F, R):
    seen = {(start, start)}
    queue = deque(seen)
    bad = []
    while queue:
        q, m = queue.popleft()
        if (q in F) != (m in F):
            bad.append(("flag", q, m))
        for (a, b), dst in R[q].items():
            md = R[m].get((b, a))
            if md is None:
                bad.append(("no mirror", q, m, a, b))
            elif (dst, md) not in seen:
                seen.add((dst, md))
                queue.append((dst, md))
    return len(seen), bad


def cn_check(start, F, R, base_children, meta_children, max_levels=50):
    def conn(n, edges):
        if n == 0:
            return True
        adj = defaultdict(set)
        for i, j in edges:
            if not (0 <= i < n and 0 <= j < n):
                return False
            adj[i].add(j)
            adj[j].add(i)
        seen, stack = {0}, [0]
        while stack:
            v = stack.pop()
            for w in adj[v]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        return len(seen) == n

    Q = frozenset(R[start].values())
    history, counts, bad = [], [], []
    level = 1
    while Q not in history and level <= max_levels:
        history.append(Q)
        children = base_children if level == 1 else meta_children
        edges = defaultdict(set)
        for q in Q:
            for (a, b), dst in R[q].items():
                if dst in F and a[2] == b[2] and a[1] != b[1]:
                    edges[a[2]].add((min(a[1], b[1]), max(a[1], b[1])))
        for t in set(edges) - set(children):
            bad.append((level, t, "unknown parent type"))
        for t, subs in children.items():
            if not conn(len(subs), edges[t]):
                bad.append((level, t))
        counts.append(sum(len(v) for v in edges.values()))
        Q = frozenset(dst for q in Q for dst in R[q].values())
        level += 1
    return counts, history.index(Q) + 1 if Q in history else None, bad


def primitive_power(meta_children):
    types = sorted(meta_children)
    n = len(types)
    ix = {t: i for i, t in enumerate(types)}
    reach = [[0] * n for _ in range(n)]
    for p, cs in meta_children.items():
        for c in cs:
            reach[ix[p]][ix[c]] = 1
    cur = [row[:] for row in reach]
    for k in range(1, 60):
        if all(all(r) for r in cur):
            return k
        cur = [[1 if any(cur[i][x] and reach[x][j] for x in range(n)) else 0 for j in range(n)] for i in range(n)]
    return None


def tot_check(start, R, base_tiles_edges, base_children, meta_children):
    """(Tot) on the exported recogniser: subset construction over first components against the legal addresses."""
    Rb = by_first(R)

    def legal_next(ls):
        if ls == "start":
            return {("edge", e, t): ("base", t) for t, ne in base_tiles_edges.items() for e in range(ne)}
        layer, cur = ls
        children = base_children if layer == "base" else meta_children
        return {("subtile", i, p): ("meta", p) for p, cs in children.items() for i, c in enumerate(cs) if c == cur}

    s0 = (frozenset([start]), "start")
    seen, queue = {s0}, deque([s0])
    stuck = illegal = 0
    while queue:
        S, ls = queue.popleft()
        nxt = defaultdict(set)
        for q in S:
            for a, lst in Rb[q].items():
                for b, dst in lst:
                    nxt[a].add(dst)
        lt = legal_next(ls)
        illegal += sum(1 for a in nxt if a not in lt)
        for a, ld in lt.items():
            if a not in nxt:
                stuck += 1
                continue
            key = (frozenset(nxt[a]), ld)
            if key not in seen:
                seen.add(key)
                queue.append(key)
    return len(seen), stuck, illegal


# ---------------------------------------------------------------- brute force on concrete addresses


def tile_addresses(top, level, base_children, meta_children):
    """All tile addresses (t0, (s1,t1), ..., (sn,tn)) of the level-fold supertile of type top."""
    out = []

    def rec(lvl, typ, tail):
        if lvl == 1:
            for i, b in enumerate(base_children[typ]):
                out.append((b, (("subtile", i, typ),) + tail))
            return
        for i, c in enumerate(meta_children[typ]):
            rec(lvl - 1, c, (("subtile", i, typ),) + tail)

    rec(level, top, ())
    return out


def partners_R(start, F, Rb, t0, e, tail):
    """All (state, B) reached by R on the edge address ((edge e of t0),) + tail."""
    cur = [(start, ())]
    for a in (("edge", e, t0),) + tail:
        nxt = []
        for q, bs in cur:
            for b, dst in Rb[q].get(a, []):
                nxt.append((dst, bs + (b,)))
        cur = nxt
    return cur


def brute(start, F, R, alpha, base_children, meta_children, level, tops=None):
    """Follow accepted pairs around every corner of every tile of every level-fold supertile, by R alone."""
    Rb = by_first(R)
    stats = Counter()
    chains = set()
    viol = []
    for top in sorted(meta_children) if tops is None else tops:
        tiles = tile_addresses(top, level, base_children, meta_children)
        stats["tiles"] += len(tiles)
        partner = {}
        for t0, tail in tiles:
            for e in range(len(alpha[t0])):
                runs = partners_R(start, F, Rb, t0, e, tail)
                acc = [bs for q, bs in runs if q in F]
                if not runs:
                    viol.append(("no run", top, t0, e, tail))
                if len(acc) > 1:
                    viol.append(("two accepted partners", top, t0, e, tail))
                if acc:
                    b = acc[0]
                    partner[(t0, tail, e)] = (b[0][2], b[1:], b[0][1])
                    stats["accepted edges"] += 1
        # symmetry of the pairing
        for (t0, tail, e), (u0, utail, f) in partner.items():
            if partner.get((u0, utail, f)) != (t0, tail, e):
                viol.append(("asymmetric", top, t0, tail, e))
        for t0, tail in tiles:
            for b0 in range(len(alpha[t0])):
                cur = (t0, tail, b0)
                theta = 0
                names = [(t0, b0)]
                ok = None
                for _ in range(14):
                    theta += alpha[cur[0]][cur[2]]
                    if theta > 12:
                        viol.append(("passes", top, t0, tail, b0))
                        ok = False
                        break
                    p = partner.get(cur)
                    if p is None:
                        break  # not accepted at this length (boundary of the supertile)
                    u0, utail, f = p
                    names.append((u0, f))
                    if theta == 12:
                        if u0 == t0 and utail == tail and f == (b0 - 1) % len(alpha[t0]):
                            ok = True
                        else:
                            viol.append(("closes elsewhere", top, t0, tail, b0, u0, utail, f))
                            ok = False
                        break
                    nxt = (u0, utail, (f + 1) % len(alpha[u0]))
                    if nxt == (t0, tail, b0):
                        viol.append(("early return", top, t0, tail, b0))
                        ok = False
                        break
                    cur = nxt
                if ok:
                    stats["corners closed"] += 1
                    chains.add(tuple(names))
    return stats, chains, viol


def main():
    datadir, fam = sys.argv[1], sys.argv[2]
    start, F, R = load_R(f"{datadir}/{fam}-recogniser.toml")
    tstart, TF, T = load_T(f"{datadir}/{fam}-transducer.toml")
    fine = tomli.load(open(f"{datadir}/{fam}-cs-fine.toml", "rb"))
    base = fine["base_layer"]
    meta = fine["layers"][base]["parent"]
    base_children = fine["layers"][base]["subtiles"]
    meta_children = fine["layers"][meta]["subtiles"]
    print(f"{fam}: R {len(R)} states ({len(F)} acc), {sum(len(m) for m in R.values())} transitions; T {len(T)} states ({len(TF)} acc), "
          f"{sum(len(m) for m in T.values())} transitions")

    polys = base_polygons(datadir, fam)
    alpha = {}
    for t, pts in polys.items():
        alpha[t] = exact_angles(pts)
        bad = exact_simple(pts)
        print(f"  {t}: angles/30deg {alpha[t]} sum {sum(alpha[t])} (want {6 * (len(pts) - 2)}); exact simplicity/orientation problems: {bad}")

    print("  (P) first positive power:", primitive_power(meta_children))
    sigma = NEST[fam]
    print("  nest legal:", meta_children[sigma[2]][sigma[1]] == sigma[2])

    n, bad = sym_check(start, F, R)
    print(f"  (Sym) pairs walked {n}; failures {len(bad)}")

    tried, never, noread, longest = e_check(TF, T, sigma)
    print(f"  (E) states with a transition on {sstr(sigma)}: {tried}; never accepting {len(never)}; reaching a state that cannot read it {len(noread)}; longest {longest}")

    kinds, total, acc_chains, viol = v_check(start, F, R, alpha)
    deg = Counter(len(c) - 1 for c in acc_chains)
    print(f"  (V) first-symbol chains: same {kinds['same']}, other {kinds['other']}, pass {kinds['pass']}; product states {total}; "
          f"accepted chains {len(acc_chains)} {dict(sorted(deg.items()))}; violations {len(viol)}")

    counts, rep, bad = cn_check(start, F, R, base_children, meta_children)
    print(f"  (Cn) joined pairs by level {counts}; state set of level {len(counts) + 1} equals that of level {rep}; not connected {bad}")

    edges = {t: fine["tiles"][t]["edges"] for t in fine["layers"][base]["tiles"]}
    print("  (Tot) on the export: product states %d, stuck %d, illegal %d" % tot_check(start, R, edges, base_children, meta_children))

    if "--brute" in sys.argv:
        lvl = int(sys.argv[sys.argv.index("--brute") + 1])
        for L in range(1, lvl + 1):
            stats, chains, viol = brute(start, F, R, alpha, base_children, meta_children, L)
            print(f"  brute level {L}: {dict(stats)}; distinct chains {len(chains)}; not among (V)'s accepted {len(chains - acc_chains)}; "
                  f"(V)'s accepted not seen {len(acc_chains - chains)}; violations {len(viol)} {viol[:2]}")
    return acc_chains


if __name__ == "__main__":
    main()
