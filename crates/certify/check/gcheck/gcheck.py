#!/usr/bin/env python3
"""gcheck: the finite checks behind "the placed tiles do not overlap" (assumption (G)).

usage: gcheck.py DATADIR (hat|spectre) [--controls] [--patch N] [--overlap N]

  --controls  corruptions that the checks must detect (see the end of main)
  --patch N   cross-check of (V) against geometry: place the N-fold deflation of every metatile and
              compare the corner chains found from positions with the chains (V) accepts
  --overlap N brute-force look at the conclusion, in floating point: sample points of every tile of
              the N-fold deflations against every nearby tile (not part of the argument)

DATADIR is the output of the export (see ../README.md).

The argument (Appendix D of the certificates paper, "The placed tiles do not overlap") takes one
tiling X, the union of a nested sequence of supertiles S_1 < S_2 < ..., each the same child of the next,
and treats it as an abstract surface: one polygon per tile address, glued along the pairs of edges
the recogniser R accepts. Soundness (t1check) says the placement map D from X to the plane puts
glued edges on top of each other, so D is a local isometry away from the vertices. If in addition

  (Sym) the accepted language is symmetric: R accepts (A, B) exactly when it accepts (B, A);
  (E)   every edge of every tile of X is glued: from every state the transducer T can be in
        after a legal edge address whose top type is the nest's, reading the symbol of the nest
        again and again reaches an accepting state;
  (V)   every vertex closes at one full turn: following accepted pairs around a corner of a tile,
        the corners met sum to exactly 360 degrees and the walk is then back at the same tile,
        the same address symbol for symbol, and the same corner;
  (Cn)  every supertile is connected: at every level, the children of each type are joined by
        accepted pairs whose lowest common supertile is that parent;
  (P)   the base polygons are simple and anticlockwise with every corner between 90 and 270
        degrees (exact arithmetic), and every type occurs in X at every level (the substitution
        is primitive on the refined types);

then X is a connected complete flat surface without boundary, D is a covering of the plane and
hence a bijection, and no two tiles of X overlap. Every supertile of every type and level occurs
in X, which is (G).

Each of (Sym), (E), (V), (Cn), (P) is a finite computation on the exported automata and on the
exact corner angles of the base polygons. None of them uses completeness (T2) or (G).

Exits non-zero if any check fails.
"""
import math
import os
import sys
from collections import Counter, deque
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "t1check"))
sys.path.insert(0, os.path.join(HERE, "..", "trcheck"))

import trcheck  # noqa: E402
from t1check import System, check_recogniser, load_recogniser  # noqa: E402
from trcheck import load_transducer  # noqa: E402

FULL_TURN = 12  # corner angles are counted in units of 30 degrees

# The nest of supertiles that defines X: the repeating part of the default root of each family
# (crates/tiling-core, Tiling::default_root).
NESTS = {
    "hat": [("subtile", 4, "F0")],
    "spectre": [("subtile", 2, "Delta")],
}
# Nests that must FAIL (E): tilings with a boundary between infinite supertiles (see ../singular)
# and the cone root, child 0 of F0, whose tiling does not fill the plane.
SINGULAR = {
    "hat": [[("subtile", 5, "F0")], [("subtile", 5, "F1")], [("subtile", 0, "F0")]],
    "spectre": [[("subtile", 7, "Psi")], [("subtile", 7, "Pi"), ("subtile", 7, "Xi")]],
}


def sym_str(s):
    return f"({s[0]} {s[1]} of {s[2]})"


# ----------------------------------------------------------------- (P) the base polygons


def corner_angles(S, t):
    """Interior angle at each vertex of base tile t, in units of 30 degrees. Exact.

    Vertex j is the start of edge j. The turn from the incoming to the outgoing edge is the k
    (between -5 and 5) for which the incoming edge vector, rotated by 30k degrees, is a positive
    multiple of the outgoing one; it is found by exact arithmetic over Q(sqrt 3), and exactly one
    k must qualify. The interior angle is 180 degrees less the turn.
    """
    xy = true_vertices(S, t)
    m = len(xy)
    edge = [(q3_sub(xy[(j + 1) % m][0], xy[j][0]), q3_sub(xy[(j + 1) % m][1], xy[j][1])) for j in range(m)]
    angles = []
    for j in range(m):
        u, w = edge[j - 1], edge[j]
        turns = []
        for k in range(-5, 6):
            v = u
            for _ in range(k % 12):
                v = rot30(v)
            cross = q3_sub(q3_mul(v[0], w[1]), q3_mul(v[1], w[0]))
            dot = q3_add(q3_mul(v[0], w[0]), q3_mul(v[1], w[1]))
            if q3_sign(cross) == 0 and q3_sign(dot) > 0:
                turns.append(k)
        assert len(turns) == 1, (t, j, "the turn at this vertex is not a multiple of 30 degrees below 180", turns)
        angles.append(6 - turns[0])
    return angles


def true_vertices(S, t):
    """The vertices of base tile t under the true shape, each as exact (x, y) over Q(sqrt 3)."""
    K = S.geo.K
    pts, closed = S.tile_outline(t)
    assert closed
    out = []
    for q in pts:
        acc = K.zero
        for x in q:
            acc = K.add(acc, x)
        out.append(exact_xy(S, acc))
    return out


# Exact coordinates: a point of K = Q(zeta_6) or Q(zeta_12) has real and imaginary parts in Q(sqrt 3).
# A number a + b sqrt(3) is the pair (a, b) of Fractions.


def q3_sub(u, v):
    return (u[0] - v[0], u[1] - v[1])


def q3_add(u, v):
    return (u[0] + v[0], u[1] + v[1])


def rot30(p):
    """The exact point (x, y) turned by 30 degrees: cos 30 = sqrt(3)/2, sin 30 = 1/2."""
    c, sn = (Fraction(0), Fraction(1, 2)), (Fraction(1, 2), Fraction(0))
    x, y = p
    return (q3_sub(q3_mul(x, c), q3_mul(y, sn)), q3_add(q3_mul(x, sn), q3_mul(y, c)))


def q3_mul(u, v):
    return (u[0] * v[0] + 3 * u[1] * v[1], u[0] * v[1] + u[1] * v[0])


def q3_sign(u):
    a, b = u
    if a >= 0 and b >= 0:
        return 1 if (a > 0 or b > 0) else 0
    if a <= 0 and b <= 0:
        return -1
    # opposite signs: compare a^2 with 3 b^2 (never equal, sqrt(3) being irrational)
    bigger_a = a * a > 3 * b * b
    return (1 if a > 0 else -1) if bigger_a else (1 if b > 0 else -1)


def exact_xy(S, x):
    """Real and imaginary parts of a field element, each as a + b sqrt(3)."""
    half = Fraction(1, 2)
    if S.n == 6:  # basis 1, zeta_6 = 1/2 + i sqrt(3)/2
        c0, c1 = x
        xy = ((c0 + c1 * half, Fraction(0)), (Fraction(0), c1 * half))
    else:  # n == 12: basis 1, zeta, zeta^2, zeta^3 with zeta = sqrt(3)/2 + i/2
        c0, c1, c2, c3 = x
        xy = ((c0 + c2 * half, c1 * half), (c1 * half + c3, c2 * half))
    z = S.geo.K.to_complex(x)
    r3 = math.sqrt(3)
    assert abs(float(xy[0][0]) + float(xy[0][1]) * r3 - z.real) < 1e-9 and abs(float(xy[1][0]) + float(xy[1][1]) * r3 - z.imag) < 1e-9
    return xy


def cross_sign(o, p, q):
    """Sign of (p - o) x (q - o), exactly."""
    ux, uy = q3_sub(p[0], o[0]), q3_sub(p[1], o[1])
    vx, vy = q3_sub(q[0], o[0]), q3_sub(q[1], o[1])
    return q3_sign(q3_sub(q3_mul(ux, vy), q3_mul(uy, vx)))


def between(a, b, c):
    """For c on the line ab: is c on the closed segment ab? (sign of (a - c).(b - c) <= 0)"""
    ux, uy = q3_sub(a[0], c[0]), q3_sub(a[1], c[1])
    vx, vy = q3_sub(b[0], c[0]), q3_sub(b[1], c[1])
    dot = q3_mul(ux, vx)
    dot2 = q3_mul(uy, vy)
    return q3_sign((dot[0] + dot2[0], dot[1] + dot2[1])) <= 0


def segments_meet(p1, p2, p3, p4):
    """Do the closed segments p1p2 and p3p4 share a point? Exact."""
    d1, d2 = cross_sign(p3, p4, p1), cross_sign(p3, p4, p2)
    d3, d4 = cross_sign(p1, p2, p3), cross_sign(p1, p2, p4)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return True
    return (d1 == 0 and between(p3, p4, p1)) or (d2 == 0 and between(p3, p4, p2)) \
        or (d3 == 0 and between(p1, p2, p3)) or (d4 == 0 and between(p1, p2, p4))


def polygon_checks(S):
    """Angles of every base tile; bad lists failures of: angles, orientation, simplicity. All exact."""
    alpha, bad = {}, []
    for t in S.g["layers"][S.base]["tiles"]:
        angles = corner_angles(S, t)
        m = len(angles)
        alpha[t] = angles
        # every corner between 90 and 270 degrees (the uniform-radius step of the proof uses this)
        if sum(angles) != 6 * (m - 2) or any(a < 3 or a > 9 for a in angles):
            bad.append((t, "corner angles", angles))
        xy = true_vertices(S, t)
        # twice the signed area, exactly
        area = (Fraction(0), Fraction(0))
        for k in range(m):
            a, b = xy[k], xy[(k + 1) % m]
            term = q3_sub(q3_mul(a[0], b[1]), q3_mul(a[1], b[0]))
            area = (area[0] + term[0], area[1] + term[1])
        if q3_sign(area) <= 0:
            bad.append((t, "not anticlockwise"))
        for i in range(m):
            for j in range(i + 1, m):
                if j == i + 1 or (i == 0 and j == m - 1):
                    continue  # edges that share a vertex
                if segments_meet(xy[i], xy[(i + 1) % m], xy[j], xy[(j + 1) % m]):
                    bad.append((t, "edges meet", i, j))
    return alpha, bad


def primitive(S):
    """First power of the child-count matrix on the refined metatile types with all entries positive."""
    sub = S.fine["layers"][S.meta]["subtiles"]
    types = sorted(sub)
    idx = {t: i for i, t in enumerate(types)}
    n = len(types)
    m = [[0] * n for _ in range(n)]
    for parent, children in sub.items():
        for c in children:
            m[idx[parent]][idx[c]] += 1
    p = [row[:] for row in m]
    for k in range(1, 51):
        if all(v > 0 for row in p for v in row):
            return k
        p = [[sum(p[i][x] * m[x][j] for x in range(n)) for j in range(n)] for i in range(n)]
    return None


# ----------------------------------------------------------------- (Sym) symmetry of the language


def index_transitions(trans):
    """src -> a -> [(b, dst)]."""
    by = {}
    for src, a, b, dst in trans:
        by.setdefault(src, {}).setdefault(a, []).append((b, dst))
    return by


def symmetry_check(start, accepting, trans):
    """Is the accepted language closed under exchanging the two addresses?

    Walks the pairs (q, q') reached by a string and by its mirror image. R is deterministic on pairs
    of symbols (asserted), so the mirror of a readable string must be readable and must end in a
    state with the same accepting flag.
    """
    out = {}
    for src, a, b, dst in trans:
        assert (a, b) not in out.setdefault(src, {}), "recogniser is not deterministic"
        out[src][(a, b)] = dst
    bad = []
    seen = {(start, start)}
    queue = deque(seen)
    while queue:
        q, m = queue.popleft()
        if (q in accepting) != (m in accepting):
            bad.append(("accepting flags differ", q, m))
        for (a, b), dst in out.get(q, {}).items():
            mdst = out.get(m, {}).get((b, a))
            if mdst is None:
                bad.append(("no mirror transition", q, m, sym_str(a), sym_str(b)))
                continue
            if (dst, mdst) not in seen:
                seen.add((dst, mdst))
                queue.append((dst, mdst))
    return len(seen), bad


# ----------------------------------------------------------------- (E) every edge is glued


def legal_next(S, alpha, where):
    """The symbols that may follow in a legal edge address, with the place each leads to.

    where is "start", ("base", base tile type) after the first symbol, or ("meta", metatile type)
    after any later one.
    """
    if where == "start":
        return {("edge", e, t): ("base", t) for t, a in alpha.items() for e in range(len(a))}
    layer, cur = where
    children = S.fine["layers"][S.base if layer == "base" else S.meta]["subtiles"]
    return {("subtile", i, parent): ("meta", parent) for parent, cs in children.items() for i, c in enumerate(cs) if c == cur}


def transducer_states_by_place(S, t_start, t_trans, alpha):
    """Where the transducer can be after a legal edge address: the set of (state, where), and the
    list of (state, where, symbol) at which it cannot read a legal symbol."""
    first = (t_start, "start")
    seen, queue = {first}, deque([first])
    unreadable = []
    while queue:
        q, where = queue.popleft()
        for a, there in legal_next(S, alpha, where).items():
            nxt = t_trans[q].get(sym_str(a))
            if nxt is None:
                unreadable.append((q, where, sym_str(a)))
                continue
            node = (nxt[0], there)
            if node not in seen:
                seen.add(node)
                queue.append(node)
    return seen, unreadable


def nest_check(t_start, t_accepting, t_trans, cycle, starts):
    """From each (state, phase) in starts, does reading the cycle for ever reach an accepting state?

    Returns (pairs tried, pairs that reach a non-accepting state without a transition on the
    cycle's symbol, the longest run to acceptance, pairs caught in a loop of non-accepting states).
    """
    cyc = [sym_str(s) for s in cycle]
    p = len(cyc)
    longest = 0
    stuck = []
    loops = []
    for q0, phase0 in sorted(starts):
        q, phase, steps, seen = q0, phase0, 0, set()
        while True:
            if q in t_accepting:
                longest = max(longest, steps)
                break
            if (q, phase) in seen:
                loops.append((q0, phase0))
                break
            seen.add((q, phase))
            nxt = t_trans[q].get(cyc[phase])
            if nxt is None:
                stuck.append((q0, phase0))
                break
            q, phase, steps = nxt[0], (phase + 1) % p, steps + 1
    return len(starts), stuck, longest, loops


def edge_check(S, T, alpha, cycle):
    """(E): from every state the transducer can be in after a legal edge address whose top type is
    the type a symbol of the cycle may follow, reading the cycle from that symbol on reaches an
    accepting state.

    Returns (pairs tried, failures, the longest run to acceptance, pairs that never accept). The
    failures are the pairs that never accept, the pairs that get stuck, the legal symbols the
    transducer cannot read, and "nothing to try".
    """
    t_start, t_acc, t_trans = T
    children = S.fine["layers"][S.meta]["subtiles"]
    reach, unreadable = transducer_states_by_place(S, t_start, t_trans, alpha)
    starts = set()
    for phase, (_, i, parent) in enumerate(cycle):
        below = children[parent][i]  # the type the address must have reached for this symbol to follow
        starts |= {(q, phase) for (q, where) in reach if where == ("meta", below)}
    tried, stuck, longest, loops = nest_check(t_start, t_acc, t_trans, cycle, starts)
    failures = loops + stuck + unreadable + ([] if tried else ["nothing to try"])
    return tried, failures, longest, loops


def self_cycles(S):
    """All nests of period one: (child index, type) with that child of the type again that type."""
    return [[("subtile", i, t)] for t, subs in sorted(S.fine["layers"][S.meta]["subtiles"].items())
            for i, s in enumerate(subs) if s == t]


# ----------------------------------------------------------------- (V) every vertex closes


def vertex_check(start, accepting, trans, alpha, limit=5_000_000):
    """Follow accepted pairs around every corner of every tile.

    A chain is a sequence of tiles t_0, t_1, ... around one vertex: pair i reads the address of
    t_(i-1) with the edge b_(i-1) leaving the vertex, against the address of t_i with the edge f_i
    arriving at it; then b_i = f_i + 1. The first symbols fix the tile types, the edges and so the
    corner angles. A chain is cut where the angles first reach a full turn:

      closed     the sum is exactly a full turn, and the first symbol of the closing pair names
                 the type of t_0 and the edge before b_0;
      misclosed  the sum is exactly a full turn, but the closing pair names another type or edge;
      overshoot  the sum passes a full turn without equalling it.

    The chains are then read on, all pairs in parallel, over every continuation the recogniser can
    read. A state in which every pair is accepted must come from a closed chain, with the last
    address equal to the first symbol for symbol, and no earlier tile of the chain equal to the
    first at the same corner. (The count of product states includes the bits that record these
    equalities.)
    """
    by = index_transitions(trans)
    nedges = {t: len(a) for t, a in alpha.items()}
    stats = Counter()
    bad = []
    seen = set()
    queue = deque()
    accepted_chains = set()

    def push(state):
        if state not in seen:
            seen.add(state)
            queue.append(state)

    # first symbols
    for t0 in sorted(alpha):
        for e in range(nedges[t0]):
            def extend(t_prev, b_prev, total, names, states, early):
                options = by.get(start, {}).get(("edge", b_prev, t_prev), [])
                if not options:
                    bad.append(("no start transition", t_prev, b_prev))
                for b, q in options:
                    if b[0] != "edge" or b[2] not in alpha or b[1] >= nedges[b[2]]:
                        bad.append(("start transition does not name an edge of a base tile", sym_str(b)))
                        continue
                    f, t = b[1], b[2]
                    if total == FULL_TURN:
                        kind = "closed" if (t == t0 and f == (e - 1) % nedges[t0]) else "misclosed"
                        stats[f"chains {kind}"] += 1
                        if kind == "closed":
                            stats[f"degree {len(states) + 1}"] += 1
                        push((kind, names + ((t, f),), states + (q,), kind == "closed", early))
                        continue
                    corner = (f + 1) % nedges[t]
                    new_total = total + alpha[t][corner]
                    flag = t == t0 and corner == e
                    if new_total > FULL_TURN:
                        stats["chains overshoot"] += 1
                        push(("overshoot", names + ((t, f),), states + (q,), False, early + (flag,)))
                    else:
                        extend(t, corner, new_total, names + ((t, f),), states + (q,), early + (flag,))

            extend(t0, e, alpha[t0][e], ((t0, e),), (), ())

    # later symbols
    while queue:
        if len(seen) > limit:
            bad.append(("state limit exceeded", len(seen)))
            break
        kind, names, states, eq, early = queue.popleft()
        k = len(states)
        acc = [q in accepting for q in states]
        for i, flag in enumerate(early):
            if flag and all(acc[: i + 1]):
                bad.append(("a chain returns to its first tile before a full turn", kind, states[: i + 1]))
        if all(acc):
            stats[f"accepted {kind}"] += 1
            if kind != "closed":
                bad.append((f"every pair of a {kind} chain is accepted", states))
            elif not eq:
                bad.append(("a closed chain ends on a different address", states))
            else:
                accepted_chains.add(names)
        first = by.get(states[0], {})
        for x0 in first:
            # all (x_1 .. x_k) with pair i readable from states[i - 1] on (x_(i-1), x_i)
            partial = [((), x0, ())]  # (new states, last symbol, early flags)
            for i in range(k):
                nxt = []
                for new_states, x_prev, new_early in partial:
                    for b, dst in by.get(states[i], {}).get(x_prev, []):
                        ne = new_early
                        if i < len(early):
                            ne = new_early + (early[i] and b == x0,)
                        nxt.append((new_states + (dst,), b, ne))
                partial = nxt
                if not partial:
                    break
            for new_states, x_last, new_early in partial:
                push((kind, names, new_states, eq and x_last == x0, new_early))
    stats["product states"] = len(seen)
    stats["accepted chains"] = len(accepted_chains)
    return stats, bad, accepted_chains


def specialise(S, v):
    """A formal position (one coordinate per shape parameter) as a point of the true shape: the
    sum of its coordinates, an element of K. On the spectre there is one coordinate."""
    K = S.geo.K
    acc = K.zero
    for x in v:
        acc = K.add(acc, x)
    return acc


def patch_chains(S, depth):
    """The corner chains seen in placed patches, found from positions alone.

    Places every base tile of the depth-fold deflation of every refined metatile by the deflation
    diagrams (as t1check's patch comparison does), finds for each directed tile edge the tile that
    owns the reversed edge, and walks around every tile corner. Edges are matched by their
    physical end points (positions specialised to the true shape). Returns the set of chains
    ((t_0, e), (t_1, f_1), ..., (t_0, e - 1)) that close inside the patch, in the notation of
    vertex_check, and the number of corners walked.
    """
    geo = S.geo
    diagrams = {(L, t): S.diagram(L, t) for L in (S.base, S.meta) for t in S.g["layers"][S.meta]["tiles"]}
    fine_meta = S.fine["layers"][S.meta]["subtiles"]
    fine_base = S.fine["layers"][S.base]["subtiles"]
    identity = (0, geo.vzero(S.dim[S.meta]))
    chains, corners = set(), 0
    for top in sorted(fine_meta):
        tiles = []

        def descend(level, ftype, placement):
            if level == 1:
                d = diagrams[(S.base, S.to_coarse[ftype])]
                frame = S.deflate_placement(S.base, placement)
                for i, sub in enumerate(fine_base[ftype]):
                    tiles.append((sub, geo.compose(frame, d["placement"][i])))
                return
            d = diagrams[(S.meta, S.to_coarse[ftype])]
            frame = S.deflate_placement(S.meta, placement)
            for i, sub in enumerate(fine_meta[ftype]):
                descend(level - 1, sub, geo.compose(frame, d["placement"][i]))

        descend(depth, top, identity)
        polys, owner = [], {}
        for idx, (base_type, (r, o)) in enumerate(tiles):
            proto, _ = S.tile_outline(base_type)
            # physical positions: the formal position specialised to the true shape
            pts = [specialise(S, geo.vadd(o, geo.vrot(q, r))) for q in proto]
            polys.append((base_type, pts))
            for e in range(len(pts)):
                owner[(pts[e], pts[(e + 1) % len(pts)])] = (idx, e)
        for idx, (t0, pts) in enumerate(polys):
            m = len(pts)
            for e in range(m):
                names = [(t0, e)]
                cur, b = idx, e
                for _ in range(12):
                    cpts = polys[cur][1]
                    nxt = owner.get((cpts[(b + 1) % len(cpts)], cpts[b]))
                    if nxt is None:
                        names = None  # the vertex is on the boundary of the patch
                        break
                    cur, f = nxt
                    names.append((polys[cur][0], f))
                    if cur == idx and f == (e - 1) % m:
                        break
                    b = (f + 1) % len(polys[cur][1])
                else:
                    names = None
                if names is not None:
                    corners += 1
                    chains.add(tuple(names))
    return chains, corners


def place_patch(S, diagrams, depth, top):
    """(base type, placement) of every base tile of the depth-fold deflation of the refined metatile top."""
    geo = S.geo
    fine_meta = S.fine["layers"][S.meta]["subtiles"]
    fine_base = S.fine["layers"][S.base]["subtiles"]
    tiles = []

    def descend(level, ftype, placement):
        if level == 1:
            d = diagrams[(S.base, S.to_coarse[ftype])]
            frame = S.deflate_placement(S.base, placement)
            for i, sub in enumerate(fine_base[ftype]):
                tiles.append((sub, geo.compose(frame, d["placement"][i])))
            return
        d = diagrams[(S.meta, S.to_coarse[ftype])]
        frame = S.deflate_placement(S.meta, placement)
        for i, sub in enumerate(fine_meta[ftype]):
            descend(level - 1, sub, geo.compose(frame, d["placement"][i]))

    descend(depth, top, (0, geo.vzero(S.dim[S.meta])))
    return tiles


def overlap_scan(S, depth, spacing=0.3, margin=0.05, corrupt=False):
    """Brute force, in floating point: does a sample point of one placed tile lie inside another?

    Not part of the argument: a direct look at its conclusion on the depth-fold deflation of every
    refined metatile. Each base polygon gets a grid of interior sample points (the given spacing,
    at least the margin away from its boundary); a point of tile A that is inside tile B by more
    than the margin is an overlap. With corrupt=True one tile of each patch of more than four tiles
    is slid 0.6 of an edge length along its first edge, which the scan must report.

    Returns (tiles, pairs of tiles with overlapping bounding boxes, overlaps found).
    """
    import numpy as np

    geo = S.geo
    diagrams = {(L, t): S.diagram(L, t) for L in (S.base, S.meta) for t in S.g["layers"][S.meta]["tiles"]}

    def inside(poly, pts, m):
        """Boolean array: which pts are inside the anticlockwise polygon poly by more than m."""
        x, y = pts.real, pts.imag
        wind = np.zeros(len(pts), dtype=int)
        near = np.zeros(len(pts), dtype=bool)
        n = len(poly)
        for k in range(n):
            a, b = poly[k], poly[(k + 1) % n]
            cross = (b.real - a.real) * (y - a.imag) - (b.imag - a.imag) * (x - a.real)
            up = (a.imag <= y) & (b.imag > y) & (cross > 0)
            down = (a.imag > y) & (b.imag <= y) & (cross < 0)
            wind += up.astype(int) - down.astype(int)
            # distance to the segment
            d = b - a
            t = np.clip(((pts - a) * d.conjugate()).real / abs(d) ** 2, 0, 1)
            near |= np.abs(pts - (a + t * d)) <= m
        return (wind != 0) & ~near

    samples = {}
    for t in S.g["layers"][S.base]["tiles"]:
        proto, _ = S.tile_outline(t)
        c = np.array([S.true_complex(S.base, q) for q in proto])
        xs = np.arange(c.real.min(), c.real.max(), spacing)
        ys = np.arange(c.imag.min(), c.imag.max(), spacing)
        grid = (xs[:, None] + 1j * ys[None, :]).ravel()
        samples[t] = (c, grid[inside(c, grid, margin)])

    n_tiles = n_pairs = 0
    found = []
    for top in sorted(S.fine["layers"][S.meta]["subtiles"]):
        tiles = place_patch(S, diagrams, depth, top)
        placed = []
        for base_type, (r, o) in tiles:
            rot = complex(math.cos(2 * math.pi * r / S.n), math.sin(2 * math.pi * r / S.n))
            off = S.true_complex(S.base, o)
            c, pts = samples[base_type]
            placed.append((c * rot + off, pts * rot + off))
        if corrupt and len(placed) > 4:
            # move the middle tile of the list by 0.6 of the length of its first edge, along that edge
            k = len(placed) // 2
            poly, pts = placed[k]
            shift = 0.6 * (poly[1] - poly[0])
            placed[k] = (poly + shift, pts + shift)
        n_tiles += len(placed)
        cell = 8.0
        tol = 1e-9
        buckets = {}
        boxes = []
        for i, (poly, _) in enumerate(placed):
            box = (poly.real.min(), poly.real.max(), poly.imag.min(), poly.imag.max())
            boxes.append(box)
            for gx in range(int(box[0] // cell), int(box[1] // cell) + 1):
                for gy in range(int(box[2] // cell), int(box[3] // cell) + 1):
                    buckets.setdefault((gx, gy), []).append(i)
        pairs = set()
        for members in buckets.values():
            for a in members:
                for b in members:
                    # boxes that overlap by more than a rounding error (boxes that only touch are
                    # left out, so that the count does not depend on the last bit of a float)
                    if a != b and boxes[a][0] < boxes[b][1] - tol and boxes[b][0] < boxes[a][1] - tol \
                            and boxes[a][2] < boxes[b][3] - tol and boxes[b][2] < boxes[a][3] - tol:
                        pairs.add((a, b))
        n_pairs += len(pairs)
        for a, b in sorted(pairs):
            if inside(placed[b][0], placed[a][1], margin).any():
                found.append((top, a, b))
    return n_tiles, n_pairs, found


# ----------------------------------------------------------------- (Cn) every supertile is connected


def connected(nodes, edges):
    nodes = list(nodes)
    if not nodes:
        return True
    adj = {v: set() for v in nodes}
    for a, b in edges:
        if a not in adj or b not in adj:
            return False  # an accepted pair names a child the type does not have
        adj[a].add(b)
        adj[b].add(a)
    seen, stack = {nodes[0]}, [nodes[0]]
    while stack:
        v = stack.pop()
        for w in adj[v]:
            if w not in seen:
                seen.add(w)
                stack.append(w)
    return len(seen) == len(nodes)


def connectivity_check(S, start, accepting, trans):
    """For every level n and every type t: are the children of t joined by accepted pairs whose
    last symbols are (child i of t, child j of t), i != j, the string having n + 1 symbols?

    The set Q_n of states reachable by strings of exactly n symbols determines Q_(n+1), so the
    sequence is eventually periodic and finitely many levels cover all.
    """
    by_src = {}
    for src, a, b, dst in trans:
        by_src.setdefault(src, []).append((a, b, dst))
    bad = []
    info = {}
    joined = {}
    q_n = frozenset(dst for (a, b, dst) in by_src.get(start, []))  # after one symbol
    first_seen = {}
    n = 1
    while q_n not in first_seen:
        first_seen[q_n] = n
        layer = S.base if n == 1 else S.meta
        children = S.fine["layers"][layer]["subtiles"]
        edges = {t: set() for t in children}
        for q in q_n:
            for a, b, dst in by_src.get(q, []):
                if dst in accepting and a[2] == b[2] and a[1] != b[1]:
                    if a[2] not in edges:
                        bad.append((n, a[2], "accepted pair under a type that is not in this layer"))
                        continue
                    edges[a[2]].add((min(a[1], b[1]), max(a[1], b[1])))
        for t, subs in children.items():
            if not connected(range(len(subs)), edges[t]):
                bad.append((n, t, sorted(edges[t])))
        info[n] = sum(len(v) for v in edges.values())
        joined[n] = {(t, i, j) for t, v in edges.items() for (i, j) in v}
        q_n = frozenset(dst for q in q_n for (a, b, dst) in by_src.get(q, []))
        n += 1
    return dict(levels=n - 1, repeats=first_seen[q_n], edges=info, joined=joined), bad


def table_adjacent_pairs(S, layer):
    """The pairs (type, i, j) of distinct children that share an edge in the library's adjacency tables."""
    pairs = set()
    for t, table in S.fine["layers"][layer]["adjacency"].items():
        full = dict(table)
        full.update({v: k for k, v in table.items()})
        for x, y in full.items():
            if x.startswith("I.") and y.startswith("I."):
                i, j = int(x.split(".")[1]), int(y.split(".")[1])
                if i != j:
                    pairs.add((t, min(i, j), max(i, j)))
    return pairs


def totality_check(S, start, trans, alpha):
    """(Tot) on the exported recogniser: can it read every legal edge address against some partner?

    Subset construction over the first components. A node is (the set of states reachable on the
    address so far against any second address, the layer and type the address has reached). Returns
    (nodes, legal symbols on which the set of states becomes empty, symbols read that are not legal).
    """
    by = index_transitions(trans)
    first = (frozenset([start]), "start")
    seen, queue = {first}, deque([first])
    stuck = illegal = 0
    while queue:
        states, where = queue.popleft()
        nxt = {}
        for q in states:
            for a, options in by.get(q, {}).items():
                nxt.setdefault(a, set()).update(dst for _, dst in options)
        legal = legal_next(S, alpha, where)
        illegal += sum(1 for a in nxt if a not in legal)
        for a, there in legal.items():
            if a not in nxt:
                stuck += 1
                continue
            node = (frozenset(nxt[a]), there)
            if node not in seen:
                seen.add(node)
                queue.append(node)
    return len(seen), stuck, illegal


def prerequisites(S, datadir, family, start, states, accepting, trans, T, alpha):
    """What the theorem takes from the other programs, re-run here on the same exported files.

    Returns a list of (label, passed).
    """
    out = []
    diagrams = {(L, t): S.diagram(L, t) for L in (S.base, S.meta) for t in S.g["layers"][S.meta]["tiles"]}
    out.append(("soundness: the label check of t1check passes",
                check_recogniser(S, diagrams, start, states, accepting, trans, info=False)))
    nodes, stuck, illegal = totality_check(S, start, trans, alpha)
    out.append((f"(Tot) the recogniser reads every legal edge address and no other [{nodes} nodes, {stuck} stuck, {illegal} illegal]",
                stuck == 0 and illegal == 0))
    r_start, r_acc, r_trans = trcheck.load_recogniser(f"{datadir}/{family}-recogniser.toml")
    t_start, t_acc, t_trans = T
    built = trcheck.rebuild(r_start, r_trans)
    same = single = False
    if built is not None:
        b_start, b_trans = built
        reason, to_t = trcheck.compare(b_start, b_trans.__getitem__, r_acc, t_start, t_acc, t_trans)
        same = reason is None and len(to_t) == len(b_trans)
        acc_sets = [x for x in b_trans if any(r in r_acc for r, _ in x)]
        single = all(len(x) == 1 and not any(pending for _, pending in x) for x in acc_sets)
    out.append(("(M) the transducer is the machine rebuilt from this recogniser (trcheck's construction)", same))
    out.append(("(A2) every accepting set is one possibility with nothing pending", single))
    copies = all(d in t_acc and o == (a,) for q in t_acc for a, (d, o) in t_trans[q].items())
    out.append(("(K) accepting transducer states copy their input and stay accepting", copies))
    return out


# ----------------------------------------------------------------- main


def run_checks(S, start, accepting, trans, T, alpha, cycle, verbose=True, patch_depth=0):
    """Returns the names of the checks that fail."""
    failed = []

    def report(name, label, bad, extra=""):
        if bad:
            failed.append(name)
        if verbose:
            print(f"  {label}: {'ok' if not bad else 'FAIL'}{extra}" + (f"  {bad[:3]}" if bad else ""))

    pairs, bad = symmetry_check(start, accepting, trans)
    report("Sym", "(Sym) the accepted language is symmetric", bad, f" [{pairs} pairs of states walked]")

    tried, failures, longest, loops = edge_check(S, T, alpha, cycle)
    report("E", f"(E) after any legal address under the nest, reading {' '.join(sym_str(s) for s in cycle)} for ever reaches acceptance",
           failures, f" [{tried} states of the transducer tried, {len(loops)} never accepting, "
           f"{len(failures) - len(loops)} other failures, longest run {longest} symbols]")

    stats, bad, accepted_chains = vertex_check(start, accepting, trans, alpha)
    deg = Counter(len(c) - 1 for c in accepted_chains)
    report("V", "(V) every vertex closes at one full turn, on the same address", bad,
           f" [chains of first symbols: {stats['chains closed']} closed, {stats['chains misclosed']} misclosed, "
           f"{stats['chains overshoot']} overshoot; {stats['product states']} product states; chains on which every "
           f"pair comes to be accepted: {len(accepted_chains)} closed "
           f"({', '.join(f'{n} with {d} tiles' for d, n in sorted(deg.items()))}), "
           f"{stats['accepted misclosed']} misclosed, {stats['accepted overshoot']} overshoot]")
    if verbose and patch_depth:
        seen, corners = patch_chains(S, patch_depth)
        extra = seen - accepted_chains
        report("X", f"(X) cross-check: the corner chains of the placed {patch_depth}-fold deflations are accepted closed chains",
               sorted(extra), f" [{corners} interior corners walked from positions alone, {len(seen)} distinct chains, "
               f"{len(accepted_chains - seen)} accepted chains not seen at this depth]")

    info, bad = connectivity_check(S, start, accepting, trans)
    report("Cn", "(Cn) the children of every type are joined at every level", bad,
           f" [state sets by length distinct up to level {info['levels']}, then as level {info['repeats']}; "
           f"joined pairs of children by level: {info['edges']}]")
    if verbose:
        t1, t2 = table_adjacent_pairs(S, S.base), table_adjacent_pairs(S, S.meta)
        j = info["joined"]
        print(f"  info: pairs of children sharing an edge in the library's tables: {len(t1)} (tiles in metatiles), "
              f"{len(t2)} (metatiles in metatiles); the pairs joined at level 1 are the first set: {j.get(1) == t1}; "
              f"at level 2 the second: {j.get(2) == t2}; at level 3: {j.get(3) == t2}"
              + (f" ({len(j[3] - t2)} more, {len(t2 - j[3])} fewer)" if 3 in j and j[3] != t2 else ""))
    return failed


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    datadir, family = args[0], args[1]
    S = System(datadir, family)
    start, states, accepting, trans = load_recogniser(S.rec)
    T = load_transducer(f"{datadir}/{family}-transducer.toml")
    ok = True
    print(f"{family}: recogniser {len(states)} states, {len(trans)} transitions; transducer {len(T[2])} states")

    alpha, bad = polygon_checks(S)
    for t, a in alpha.items():
        print(f"  corner angles of the {t} in units of 30 degrees: {a}")
    print(f"  (P) base polygons simple, anticlockwise, corners multiples of 30 degrees from 90 to 270 (exact): {'ok' if not bad else 'FAIL'}"
          + (f"  {bad[:3]}" if bad else ""))
    ok &= not bad
    k = primitive(S)
    print(f"  (P) the substitution on the refined types is primitive: {'ok' if k else 'FAIL'} [first positive power {k}]")
    ok &= k is not None
    cycle = NESTS[family]
    subs = S.fine["layers"][S.meta]["subtiles"]
    legal = all(subs[c[2]][c[1]] == cycle[(i - 1) % len(cycle)][2] for i, c in enumerate(cycle))
    print(f"  (P) the nest {' '.join(sym_str(s) for s in cycle)} is a legal cycle of types: {'ok' if legal else 'FAIL'}")
    ok &= legal
    print("  what the theorem takes from the other programs, re-run on these files:")
    for label, passed in prerequisites(S, datadir, family, start, states, accepting, trans, T, alpha):
        print(f"    {label}: {'ok' if passed else 'FAIL'}")
        ok &= passed

    depth = int(sys.argv[sys.argv.index("--patch") + 1]) if "--patch" in sys.argv else 0
    failed = run_checks(S, start, accepting, trans, T, alpha, cycle, patch_depth=depth)
    ok &= not failed

    # which nests of period one pass (E)
    passing = []
    for cyc in self_cycles(S):
        _, failures, _, _ = edge_check(S, T, alpha, cyc)
        passing.append((sym_str(cyc[0]), not failures))
    print("  info: nests of period one, and whether (E) holds for them: "
          + ", ".join(f"{name} {'yes' if good else 'no'}" for name, good in passing))

    if "--overlap" in sys.argv:
        d = int(sys.argv[sys.argv.index("--overlap") + 1])
        n_tiles, n_pairs, found = overlap_scan(S, d)
        print(f"  (O) brute force, floating point: in the {d}-fold deflations no sample point of a tile lies inside "
              f"another tile: {'ok' if not found else 'FAIL'} [{n_tiles} tiles, {n_pairs} ordered pairs with overlapping "
              f"bounding boxes]" + (f"  {found[:3]}" if found else ""))
        ok &= not found
        _, _, found = overlap_scan(S, min(d, 3), corrupt=True)
        print(f"  (O) control, one tile of each patch moved: {'detected' if found else 'NOT DETECTED'} [{len(found)} overlapping pairs]")
        ok &= bool(found)

    if "--controls" in sys.argv:
        print("  controls (each must make the named check fail):")
        # (E): tilings with a boundary between infinite supertiles
        for cyc in SINGULAR[family]:
            tried, _, longest, loops = edge_check(S, T, alpha, cyc)
            print(f"    (E) on the nest {' '.join(sym_str(s) for s in cyc)}: "
                  f"{'fails as it must' if loops else 'PASSES (control not detected)'} [{len(loops)} of {tried} pairs never accept]")
            ok &= bool(loops)
        # (E): a transducer that cannot read the nest's symbol from one of its states
        sig = sym_str(cycle[0])
        t_start, t_acc, t_trans = T
        have = [q for q in sorted(t_trans) if sig in t_trans[q] and q not in t_acc]
        caught = 0
        for q in have:
            tt = {x: dict(m) for x, m in t_trans.items()}
            del tt[q][sig]
            _, failures, _, _ = edge_check(S, (t_start, t_acc, tt), alpha, cycle)
            caught += bool(failures)
        print(f"    (E) with the transition on {sig} deleted from one non-accepting state, all {len(have)}: "
              f"{caught} detected, {len(have) - caught} missed")
        ok &= caught == len(have)
        # (V): one corner of a base polygon changed by 30 degrees
        missed = total = 0
        for t in sorted(alpha):
            for j in range(len(alpha[t])):
                for d in (1, -1):
                    a2 = {u: list(v) for u, v in alpha.items()}
                    a2[t][j] += d
                    total += 1
                    _, bad, _ = vertex_check(start, accepting, trans, a2)
                    missed += not bad
        print(f"    (V) with one corner angle changed by 30 degrees, all {total}: {total - missed} detected, {missed} missed")
        ok &= missed == 0
        # single corruptions of the recogniser: which checks see them
        # "the next state" is taken in an order that is the same for every export (the library
        # numbers the states differently each time): breadth first from the start state, the
        # transitions of a state in the order of the printed form of their symbols
        by_src = {}
        for tr in trans:
            by_src.setdefault(tr[0], []).append(tr)
        order = trcheck.canonical_order(start, lambda q: [tr[3] for tr in sorted(
            by_src.get(q, []), key=lambda tr: (sym_str(tr[1]), sym_str(tr[2])))])
        assert set(order) == set(states), "a recogniser state is not reachable from the start"
        others = [q for q in order if q != start]
        nxt = {q: others[(others.index(q) + 1) % len(others)] for q in others}
        for label, make in (
            ("redirect one transition to the next state", lambda k: [tr if i != k else (tr[0], tr[1], tr[2], nxt[tr[3]]) for i, tr in enumerate(trans)]),
            ("delete one transition", lambda k: [tr for i, tr in enumerate(trans) if i != k]),
        ):
            c = Counter()
            unseen = []
            for k in range(len(trans)):
                t2 = make(k)
                f = []
                _, bad = symmetry_check(start, accepting, t2)
                if bad:
                    f.append("Sym")
                _, bad, _ = vertex_check(start, accepting, t2, alpha)
                if bad:
                    f.append("V")
                _, bad = connectivity_check(S, start, accepting, t2)
                if bad:
                    f.append("Cn")
                c["+".join(f) if f else "none"] += 1
                if not f:
                    unseen.append(t2)
            print(f"    {label}, all {len(trans)}, by the checks that fail (the transducer is not rebuilt): "
                  + ", ".join(f"{name} {n}" for name, n in sorted(c.items())))
            # the corruptions these three checks do not see: does the label check of t1check reject them?
            diagrams = {(L, t): S.diagram(L, t) for L in (S.base, S.meta) for t in S.g["layers"][S.meta]["tiles"]}
            rejected = sum(not check_recogniser(S, diagrams, start, states, accepting, t2, info=False) for t2 in unseen)
            print(f"      of the {len(unseen)} that pass all three, the label check of t1check rejects {rejected}"
                  + (" (a deleted transition leaves soundness intact; every deletion fails (Tot), t2check)" if "delete" in label else ""))

    print(f"  {family}: {'ALL CHECKS PASS' if ok else 'SOME CHECK FAILED'}")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
