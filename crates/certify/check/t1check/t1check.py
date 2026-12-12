"""Placement check for (T1): soundness of the neighbour recogniser.

Every state of the recogniser is given a label: the placement of its second tile relative to its
first, in exact arithmetic. The labels are propagated backwards from the accepting states (label:
identity) through the geometric deflation diagrams, and then every transition and every start
transition is checked. The soundness theorem of Appendix D of the certificates paper says why this
implies that every accepted pair of addresses names two tiles that sit edge to edge along the named
edges.

Geometry is formal: edge vectors are kept as vectors over K = Q(zeta_n) with one coordinate per
shape parameter, so that the deflation acts exactly (a K-linear map on positions, composed with
complex conjugation where the deflation reflects).

usage: t1check.py DATADIR family [--controls N] [--patch N]     (family: hat | spectre)
  --controls N  corrupt the recogniser: N random trials in each of three ways, and every redirection of
                a transition to another state of the same depth class and tile types; each must be
                rejected, and the first failing check is reported. Also: where the deflation
                reflects, four other rules for the frame of a deflated placement, each of which must
                fail (T); and a smaller family of metatile shapes, for which the deflation must fail
                to be linear
  --patch N     place every base tile of the N-fold deflation of each metatile by the diagrams and
                compare the edge-to-edge pairs found geometrically with the pairs the recogniser
                accepts; also check tile orientation and the corner sum at every interior vertex
DATADIR is written by the exporter in ../export (see ../README.md).
"""
import cmath
import json
import math
import random
import re
import sys
from collections import Counter, deque
from fractions import Fraction

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

# ----------------------------------------------------------------- the field K = Q(zeta_n)


class Field:
    def __init__(self, n):
        self.n = n
        # cyclotomic polynomial, monic, as coefficient list low to high
        self.phi = {6: [1, -1, 1], 12: [1, 0, -1, 0, 1]}[n]
        self.deg = len(self.phi) - 1
        self.zero = tuple(Fraction(0) for _ in range(self.deg))
        self.one = self.from_poly([1])
        self.zpow = [self.one]
        zeta = self.from_poly([0, 1])
        for _ in range(1, n):
            self.zpow.append(self.mul(self.zpow[-1], zeta))
        assert self.mul(self.zpow[-1], zeta) == self.one
        # complex conjugation: zeta -> zeta^(n-1), on the power basis
        self.conj_basis = [self.zpow[(n - k) % n] for k in range(self.deg)]

    def from_poly(self, coeffs):
        c = [Fraction(x) for x in coeffs]
        while len(c) > self.deg:  # reduce the top coefficient with phi
            top = c.pop()
            k = len(c) - self.deg
            for i in range(self.deg):
                c[k + i] -= top * self.phi[i]
        c += [Fraction(0)] * (self.deg - len(c))
        return tuple(c)

    def add(self, a, b):
        return tuple(x + y for x, y in zip(a, b))

    def sub(self, a, b):
        return tuple(x - y for x, y in zip(a, b))

    def neg(self, a):
        return tuple(-x for x in a)

    def mul(self, a, b):
        prod = [Fraction(0)] * (2 * self.deg - 1)
        for i, x in enumerate(a):
            if x:
                for j, y in enumerate(b):
                    prod[i + j] += x * y
        return self.from_poly(prod)

    def conj(self, a):
        out = self.zero
        for k, x in enumerate(a):
            if x:
                out = self.add(out, tuple(x * y for y in self.conj_basis[k]))
        return out

    def inv(self, a):
        # solve a * y = 1 by Gaussian elimination on the multiplication matrix
        d = self.deg
        cols = [self.mul(a, self.from_poly([0] * k + [1])) for k in range(d)]
        m = [[cols[c][r] for c in range(d)] + [self.one[r]] for r in range(d)]
        for c in range(d):
            p = next(r for r in range(c, d) if m[r][c] != 0)
            m[c], m[p] = m[p], m[c]
            piv = m[c][c]
            m[c] = [x / piv for x in m[c]]
            for r in range(d):
                if r != c and m[r][c] != 0:
                    f = m[r][c]
                    m[r] = [x - f * y for x, y in zip(m[r], m[c])]
        y = tuple(m[r][d] for r in range(d))
        assert self.mul(a, y) == self.one
        return y

    def to_complex(self, a):
        z = cmath.exp(2j * math.pi / self.n)
        return sum(float(x) * z ** k for k, x in enumerate(a))


# ----------------------------------------------------------------- vectors over K and placements


class Geo:
    """Vectors are tuples of field elements; a placement (r, o) is the map x -> zeta^r x + o."""

    def __init__(self, field):
        self.K = field
        self.n = field.n

    def vzero(self, m):
        return tuple(self.K.zero for _ in range(m))

    def vadd(self, a, b):
        return tuple(self.K.add(x, y) for x, y in zip(a, b))

    def vsub(self, a, b):
        return tuple(self.K.sub(x, y) for x, y in zip(a, b))

    def vrot(self, a, r):
        z = self.K.zpow[r % self.n]
        return tuple(self.K.mul(z, x) for x in a)

    def vconj(self, a):
        return tuple(self.K.conj(x) for x in a)

    def vscale(self, s, a):
        return tuple(self.K.mul(s, x) for x in a)

    def compose(self, p, q):
        return ((p[0] + q[0]) % self.n, self.vadd(self.vrot(q[1], p[0]), p[1]))

    def inverse(self, p):
        r = (-p[0]) % self.n
        return (r, tuple(self.K.neg(x) for x in self.vrot(p[1], r)))

    def rotation_between(self, x, y):
        """r with zeta^r x == y, or None."""
        for r in range(self.n):
            if self.vrot(x, r) == y:
                return r
        return None

    def apply_matrix(self, mat, v):
        """mat: list of rows (each a tuple of field elements); v: vector."""
        out = []
        for row in mat:
            acc = self.K.zero
            for a, x in zip(row, v):
                acc = self.K.add(acc, self.K.mul(a, x))
            out.append(acc)
        return tuple(out)


def solve_linear_map(geo, pairs, m_src, m_dst):
    """The K-linear map L: K^m_src -> K^m_dst with L(v) = p for every (v, p) in pairs."""
    K = geo.K
    # choose m_src pairs with independent v's by elimination
    basis = []
    for v, p in pairs:
        cand = basis + [(v, p)]
        if rank(K, [c[0] for c in cand]) == len(cand):
            basis = cand
        if len(basis) == m_src:
            break
    assert len(basis) == m_src, "edge vectors do not span the parameter space"
    # V has the v's as columns; L = P V^{-1}
    V = [[basis[c][0][r] for c in range(m_src)] for r in range(m_src)]
    Vinv = mat_inv(K, V)
    P = [[basis[c][1][r] for c in range(m_src)] for r in range(m_dst)]
    L = []
    for r in range(m_dst):
        row = []
        for c in range(m_src):
            acc = K.zero
            for k in range(m_src):
                acc = K.add(acc, K.mul(P[r][k], Vinv[k][c]))
            row.append(acc)
        L.append(tuple(row))
    bad = [i for i, (v, p) in enumerate(pairs) if geo.apply_matrix(L, v) != p]
    return L, bad


def rank(K, vecs):
    rows = [list(v) for v in vecs]
    rk = 0
    ncol = len(rows[0]) if rows else 0
    for c in range(ncol):
        p = next((r for r in range(rk, len(rows)) if rows[r][c] != K.zero), None)
        if p is None:
            continue
        rows[rk], rows[p] = rows[p], rows[rk]
        inv = K.inv(rows[rk][c])
        rows[rk] = [K.mul(inv, x) for x in rows[rk]]
        for r in range(len(rows)):
            if r != rk and rows[r][c] != K.zero:
                f = rows[r][c]
                rows[r] = [K.sub(x, K.mul(f, y)) for x, y in zip(rows[r], rows[rk])]
        rk += 1
    return rk


def nullspace(K, rows, ncol):
    """Basis of {v in K^ncol : row . v = 0 for every row}."""
    rows = [list(r) for r in rows]
    pivots = []
    rk = 0
    for c in range(ncol):
        p = next((r for r in range(rk, len(rows)) if rows[r][c] != K.zero), None)
        if p is None:
            continue
        rows[rk], rows[p] = rows[p], rows[rk]
        inv = K.inv(rows[rk][c])
        rows[rk] = [K.mul(inv, x) for x in rows[rk]]
        for r in range(len(rows)):
            if r != rk and rows[r][c] != K.zero:
                f = rows[r][c]
                rows[r] = [K.sub(x, K.mul(f, y)) for x, y in zip(rows[r], rows[rk])]
        pivots.append(c)
        rk += 1
    free = [c for c in range(ncol) if c not in pivots]
    basis = []
    for fcol in free:
        v = [K.zero] * ncol
        v[fcol] = K.one
        for r, pc in enumerate(pivots):
            v[pc] = K.neg(rows[r][fcol])
        basis.append(tuple(v))
    return basis


def mat_inv(K, M):
    d = len(M)
    a = [list(M[r]) + [K.one if c == r else K.zero for c in range(d)] for r in range(d)]
    for c in range(d):
        p = next(r for r in range(c, d) if a[r][c] != K.zero)
        a[c], a[p] = a[p], a[c]
        inv = K.inv(a[c][c])
        a[c] = [K.mul(inv, x) for x in a[c]]
        for r in range(d):
            if r != c and a[r][c] != K.zero:
                f = a[r][c]
                a[r] = [K.sub(x, K.mul(f, y)) for x, y in zip(a[r], a[c])]
    return [row[d:] for row in a]


# ----------------------------------------------------------------- the geometric source


class System:
    def __init__(self, datadir, family):
        self.family = family
        with open(f"{datadir}/{family}-geom.json") as f:
            self.g = json.load(f)
        with open(f"{datadir}/{family}-cs-coarse.toml", "rb") as f:
            self.coarse = tomllib.load(f)
        with open(f"{datadir}/{family}-cs-fine.toml", "rb") as f:
            self.fine = tomllib.load(f)
        with open(f"{datadir}/{family}-recogniser.toml", "rb") as f:
            self.rec = tomllib.load(f)
        self.to_coarse = dict(line.split() for line in open(f"{datadir}/{family}-refinement.tsv"))
        self.n = self.g["rotation_order"]
        self.geo = Geo(Field(self.n))
        self.base = self.g["base_layer"]
        self.meta = self.g["layers"][self.base]["parent"]
        assert self.g["layers"][self.meta]["parent"] == self.meta
        self.reflecting = {L: bool(self.g["layers"][L]["reflecting"]) for L in (self.base, self.meta)}
        self.outline_edges = {
            t: [(e["type"], e["sense"], e["rotation"]) for e in d["outline"]] for t, d in self.g["tiles"].items()
        }
        self.edgedefl = {
            L: {e: [(s["type"], s["sense"], s["rotation"]) for s in subs]
                for e, subs in self.g["layers"][L]["edgedeflations"].items()}
            for L in (self.base, self.meta)
        }
        self.setup_vectors()

    # -- shape parameters ------------------------------------------------------------------

    def exact_vector(self, L, e):
        """An edge vector of layer L as the library holds it, as an element of K.

        Valid when the layer's ring is Z[zeta_n] with zeta_n as its generator; this is asserted,
        and the value is compared with the library's floating-point rendering.
        """
        K = self.geo.K
        layer = self.g["layers"][L]
        assert layer["rotation"]["order"] == self.n
        rc = layer["rotation"]["coefficients"]
        assert rc[:2] == [0, 1] and not any(rc[2:]), f"layer {L}: generator is not the rotation"
        v = K.from_poly(layer["edgevectors"][e]["coefficients"])
        fx, fy = layer["edgevectors"][e]["float"]
        assert abs(K.to_complex(v) - complex(fx, fy)) < 1e-9, f"layer {L} edge {e}: exact value disagrees with the library's float"
        return v

    def setup_vectors(self):
        """Edge vectors per layer as vectors over K, and the linear part of each deflation.

        Base layer: one parameter per edge type (its true vector times the parameter).
        Metatile layer: the most general shapes for which every metatile outline closes. If the
        closing shapes form a d-dimensional space of assignments (edge type -> K), a position is
        recorded by its value under d basis shapes.

        Where the deflation into the metatile layer reflects, the reflection is a formal rule on
        positions: the step "edge type e at rotation rho" goes to "edge type e at rotation
        -rho - 2*phase_e", where the library's own vector for e is a positive real multiple of
        zeta^phase_e (asserted). For the library's vectors this is the mirror image. The rule is
        well defined on positions exactly when the closing shapes have a basis in which every edge
        vector is a real multiple of zeta^phase_e (check R0), and under such a basis it is complex
        conjugation of the recorded values entry by entry. It is not a statement about the true
        shapes of supertiles of level 2 and above, whose edges are not of that form.
        """
        geo, K = self.geo, self.geo.K
        gl = self.g["layers"]
        names = sorted(gl[self.base]["edgevectors"])
        true_base = {e: self.exact_vector(self.base, e) for e in names}
        self.params = {self.base: names}
        self.vec = {self.base: {}}
        for k, e in enumerate(names):
            self.vec[self.base][e] = tuple(true_base[e] if c == k else K.zero for c in range(len(names)))
        assert not self.reflecting[self.base]

        metatiles = gl[self.meta]["tiles"]
        etypes = sorted({typ for t in metatiles for (typ, _s, _r) in self.outline_edges[t]})
        self.phase = {e: 0 for e in etypes}
        if self.reflecting[self.meta]:
            for e in etypes:
                v = self.exact_vector(self.meta, e)
                th = next((k for k in range(self.n)
                           if K.conj(K.mul(K.zpow[(-k) % self.n], v)) == K.mul(K.zpow[(-k) % self.n], v)), None)
                assert th is not None, f"edge {e} is not a real multiple of a root of unity"
                self.phase[e] = th
        rows = []
        for t in metatiles:
            row = {e: K.zero for e in etypes}
            for typ, _sense, rot in self.outline_edges[t]:
                row[typ] = K.add(row[typ], K.zpow[(rot + self.phase[typ]) % self.n])
            rows.append([row[e] for e in etypes])
        basis = nullspace(K, rows, len(etypes))
        self.shape_dim = len(basis)
        self.basis_real = all(K.conj(x) == x for bvec in basis for x in bvec)
        self.params[self.meta] = [f"shape{j}" for j in range(self.shape_dim)]
        self.vec[self.meta] = {
            e: tuple(K.mul(K.zpow[self.phase[e]], basis[j][i]) for j in range(self.shape_dim))
            for i, e in enumerate(etypes)
        }
        self.meta_etypes = etypes
        self.dim = {self.base: len(names), self.meta: self.shape_dim}

        # linear part of each deflation: parent edge vector -> path of sub-edges in the child layer
        self.lin = {}
        self.lin_bad = {}
        for L in (self.base, self.meta):
            pairs = [(self.vec[self.meta][e], self.edge_path(L, e)) for e in sorted(self.edgedefl[L])]
            self.lin[L], bad = solve_linear_map(geo, pairs, self.shape_dim, self.dim[L])
            self.lin_bad[L] = [sorted(self.edgedefl[L])[i] for i in bad]

    def vconj(self, v):
        """Complex conjugation on positions (entry by entry: see setup_vectors)."""
        return self.geo.vconj(v)

    def apply_lin(self, L, v):
        """The linear part of the deflation into L, on a position of the metatile layer."""
        return self.geo.apply_matrix(self.lin[L], v)

    def edge_path(self, L, etype):
        """Displacement of the deflation of one parent edge (rotation 0) into layer L, before any reflection."""
        geo = self.geo
        pos = geo.vzero(self.dim[L])
        for styp, _sense, srot in self.edgedefl[L][etype]:
            pos = geo.vadd(pos, geo.vrot(self.vec[L][styp], srot))
        return pos

    # -- outlines and diagrams -----------------------------------------------------------

    def tile_layer(self, t):
        return self.base if t in self.g["layers"][self.base]["tiles"] else self.meta

    def tile_outline(self, t):
        geo = self.geo
        L = self.tile_layer(t)
        pts = []
        pos = geo.vzero(self.dim[L])
        for typ, _sense, rot in self.outline_edges[t]:
            pts.append(pos)
            pos = geo.vadd(pos, geo.vrot(self.vec[L][typ], rot))
        return pts, pos == geo.vzero(self.dim[L])

    def diagram(self, L, t):
        """Deflation diagram of parent tile t into layer L, following the library's construction
        (GeomSystem::deflated_tile_outline and attempt_adjacency_map) step for step.

        Returns: junctions (image of each parent vertex), endpoints (sub-edge symbol -> (p0, p1)
        as the library stores them), kinds (sub-edge symbol -> (edge type, sense) as the library
        stores them), placement (subtile index -> (r, offset)), closed, errors, outline.
        """
        geo = self.geo
        refl = self.reflecting[L]
        pts, syms, edges, junctions = [], [], [], []
        pos = geo.vzero(self.dim[L])
        for i, (typ, sense, rot) in enumerate(self.outline_edges[t]):
            subs = self.edgedefl[L][typ]
            if sense < 0:
                subs = [(a, -b, c) for (a, b, c) in reversed(subs)]
            junctions.append(self.vconj(pos) if refl else pos)
            nsub = len(subs)
            for j, (styp, ssense, srot) in enumerate(subs):
                pts.append(self.vconj(pos) if refl else pos)
                pos = geo.vadd(pos, geo.vrot(self.vec[L][styp], rot + srot))
                syms.append(f"E.{i}.{2 * j - (nsub - 1)}")
                edges.append((styp, ssense))
        closed = pos == geo.vzero(self.dim[L])
        pts.append(pos)
        if refl:
            pts.reverse()
            syms.reverse()
            edges = [(a, -b) for (a, b) in reversed(edges)]
        endpoints, kinds = {}, {}
        for k, s in enumerate(syms):
            endpoints[s] = (pts[k + 1], pts[k])
            kinds[s] = (edges[k][0], -edges[k][1])
        seeds = self.g["layers"][L]["adjacency"][t]
        subtiles = self.g["layers"][L]["subtiles"][t]
        placement = {}
        queue = deque(syms)
        errors = []
        while queue:
            sub = queue.popleft()
            other = seeds.get(sub)
            if other is None or other in endpoints:
                continue
            p0, p1 = endpoints[sub]
            kind, a, b = other.split(".")
            if kind != "I":
                errors.append(f"seed {sub} <-> {other} does not name a subtile edge")
                continue
            st, edge = int(a), int(b)
            proto, ok = self.tile_outline(subtiles[st])
            assert ok
            m = len(proto)
            q1, q0 = proto[edge], proto[(edge + 1) % m]
            r = geo.rotation_between(geo.vsub(q1, q0), geo.vsub(p1, p0))
            if r is None:
                errors.append(f"no rotation of {other} fits next to {sub}")
                continue
            offset = geo.vsub(p0, geo.vrot(q0, r))
            placed = [geo.vadd(offset, geo.vrot(q, r)) for q in proto]
            for i in range(m):
                s = f"I.{st}.{i}"
                endpoints[s] = (placed[i], placed[(i + 1) % m])
                kinds[s] = self.outline_edges[subtiles[st]][i][:2]
                queue.append(s)
            placement[st] = (r, offset)
        if len(placement) != len(subtiles):
            errors.append(f"{len(subtiles) - len(placement)} subtiles not placed")
        return dict(junctions=junctions, endpoints=endpoints, kinds=kinds, placement=placement,
                    closed=closed, errors=errors, outline=pts)

    def deflate_placement(self, L, p):
        """A placement of a parent tile, as the frame of its deflation diagram in layer L."""
        o = self.apply_lin(L, p[1])
        if self.reflecting[L]:
            return ((-p[0]) % self.n, self.vconj(o))
        return (p[0], o)

    def true_complex(self, L, v):
        """Position under the true shapes of the first level, as a complex number."""
        if L == self.meta:
            return self.true_complex(self.base, self.apply_lin(self.base, v))
        return sum(self.geo.K.to_complex(x) for x in v)


def specialise(geo, v):
    """A formal position as a point of the true shape: the sum of its coordinates (an element of K)."""
    acc = geo.K.zero
    for x in v:
        acc = geo.K.add(acc, x)
    return acc


def shoelace(pts):
    return 0.5 * sum((pts[k].conjugate() * pts[(k + 1) % len(pts)]).imag for k in range(len(pts)))


# ----------------------------------------------------------------- the recogniser


SYM = re.compile(r"\((edge|subtile) (\d+) of ([^)]+)\)")


def load_recogniser(rec):
    """(start, accepting set, transitions); a transition is (src, a, b, dst) with a, b = (kind, index, tile)."""
    states = {int(k): v for k, v in rec["states"].items()}
    accepting = {q for q, d in states.items() if d.get("accepting")}
    trans = []
    for q, d in states.items():
        for sym, dst in d.get("transitions", {}).items():
            a, b = sym.split("):(")
            ma, mb = SYM.fullmatch(a + ")"), SYM.fullmatch("(" + b)
            trans.append((q, (ma.group(1), int(ma.group(2)), ma.group(3)), (mb.group(1), int(mb.group(2)), mb.group(3)), dst))
    return rec["start"], set(states), accepting, trans


def check_recogniser(S, diagrams, start, states, accepting, trans, say=None, info=True):
    """Label every state and check every transition. Returns True if every check passes.

    say(label, bad, extra) is called once per check when given.
    """
    geo = S.geo
    ok = True

    def report(label, bad, extra=""):
        nonlocal ok
        ok &= not bad
        if say:
            say(label, bad, extra)

    # depth classes: 0 start, 1 after one symbol (a pair of base tiles), 2 deeper (a pair of metatiles)
    depth = {start: {0}}
    out_edges, in_edges = {}, {}
    for tr in trans:
        out_edges.setdefault(tr[0], []).append(tr)
        in_edges.setdefault(tr[3], []).append(tr)
    queue = deque([(start, 0)])
    while queue:
        q, dq = queue.popleft()
        for tr in out_edges.get(q, []):
            nd = min(dq + 1, 2)
            if nd not in depth.setdefault(tr[3], set()):
                depth[tr[3]].add(nd)
                queue.append((tr[3], nd))
    report("L0 every state is reachable and has one depth class (start; after one symbol; deeper)",
           [q for q in states if len(depth.get(q, ())) != 1][:5])
    if not ok:
        return False
    layer = {q: (None if 0 in v else S.base if 1 in v else S.meta) for q, v in depth.items()}

    # tile-type pair of each state, from the symbols that lead into it
    types, bad = {}, []
    for (src, a, b, dst) in trans:
        if types.setdefault(dst, (a[2], b[2])) != (a[2], b[2]):
            bad.append((dst, types[dst], (a[2], b[2])))
    report("L1 every state has one pair of tile types", bad[:5])
    bad = []
    for (src, a, b, dst) in trans:
        if src == start:
            if a[0] != "edge" or b[0] != "edge":
                bad.append((src, dst, "start symbol"))
            continue
        if a[0] != "subtile" or b[0] != "subtile":
            bad.append((src, dst, "symbol kind"))
            continue
        subs = S.fine["layers"][layer[src]]["subtiles"]
        try:
            want = (subs[a[2]][a[1]], subs[b[2]][b[1]])
        except (KeyError, IndexError):
            bad.append((src, dst, "no such subtile"))
            continue
        if types.get(src) != want:
            bad.append((src, dst, types.get(src), want))
    report("L2 symbols are consistent with the tile types of their source states", bad[:5])
    report("L3 accepting states pair a tile type with itself, in the metatile layer",
           [q for q in accepting if types.get(q, (0, 1))[0] != types.get(q, (0, 1))[1] or layer[q] != S.meta][:5])
    if not ok:
        return False

    def required(tr, g_dst):
        """The label the source of tr must carry if its target carries g_dst."""
        src, a, b, dst = tr
        L = layer[src]
        da = diagrams[(L, S.to_coarse[a[2]])]["placement"][a[1]]
        db = diagrams[(L, S.to_coarse[b[2]])]["placement"][b[1]]
        return geo.compose(geo.inverse(da), geo.compose(S.deflate_placement(L, g_dst), db))

    # labels: identity on accepting states, then backwards along transitions
    identity = (0, geo.vzero(S.dim[S.meta]))
    label = {q: identity for q in accepting}
    queue = deque(accepting)
    while queue:
        q = queue.popleft()
        for tr in in_edges.get(q, []):
            src = tr[0]
            if src == start or src in label:
                continue
            label[src] = required(tr, label[q])
            queue.append(src)
    report("L4 every state receives a label", [q for q in states if q != start and q not in label][:5])
    if not ok:
        return False

    bad, n = [], 0
    for tr in trans:
        if tr[0] == start:
            continue
        n += 1
        if required(tr, label[tr[3]]) != label[tr[0]]:
            bad.append(tr)
    report(f"T  every transition is consistent with the deflation diagrams ({n} transitions)", bad[:3],
           f" [{len(bad)} bad]" if bad else "")

    bad, n = [], 0
    for (src, a, b, dst) in trans:
        if src != start:
            continue
        n += 1
        X, _ = S.tile_outline(a[2])
        Y, _ = S.tile_outline(b[2])
        e, f = a[1], b[1]
        r = geo.rotation_between(geo.vsub(Y[(f + 1) % len(Y)], Y[f]), geo.vsub(X[e], X[(e + 1) % len(X)]))
        if r is None:
            bad.append((a, b, "edges cannot be glued"))
        elif (r, geo.vsub(X[(e + 1) % len(X)], geo.vrot(Y[f], r))) != label[dst]:
            bad.append((a, b, dst))
    report(f"G  every start transition leads to the label that glues its two edges ({n} transitions)", bad[:3],
           f" [{len(bad)} bad]" if bad else "")

    if say and info:
        seen = {}
        for q in states:
            if q != start:
                seen.setdefault((layer[q], types[q], label[q]), []).append(q)
        dup = sum(1 for v in seen.values() if len(v) > 1)
        nonacc_id = sum(1 for q in states if q != start and q not in accepting and label[q] == identity
                        and layer[q] == S.meta and types[q][0] == types[q][1])
        print(f"  info: distinct (layer, tile types, label) among {len(states) - 1} states: {len(seen)} "
              f"(groups sharing one: {dup}); non-accepting states labelled identity with equal types: {nonacc_id}")
    return ok


def patch_comparison(S, diagrams, start, accepting, trans, depth):
    """Place the depth-fold deflation of every (refined) metatile by the diagrams, find the pairs of
    base tiles that share an edge, and compare with the pairs of addresses the recogniser accepts.

    Returns a dict of counts; 'bad' lists the first discrepancies.
    """
    geo = S.geo
    fine_meta = S.fine["layers"][S.meta]["subtiles"]
    fine_base = S.fine["layers"][S.base]["subtiles"]
    by_src = {}
    for (src, a, b, dst) in trans:
        by_src.setdefault(src, {}).setdefault(a, []).append((b, dst))
    identity = (0, geo.vzero(S.dim[S.meta]))
    out = dict(tiles=0, edges=0, matched=0, boundary=0, accepted=0, interior_vertices=0, bad=[])

    def accepted_partners(addr):
        """All B with zip(addr, B) accepted, as tuples of symbols."""
        cur = [(start, ())]
        for sym in addr:
            nxt = []
            for q, bs in cur:
                for b, dst in by_src.get(q, {}).get(sym, []):
                    nxt.append((dst, bs + (b,)))
            cur = nxt
        return {bs for q, bs in cur if q in accepting}

    for top in sorted(fine_meta):
        # tiles: (address tail as symbols from level 1 up, base type, placement)
        tiles = []

        def descend(level, ftype, placement, tail):
            if level == 1:
                d = diagrams[(S.base, S.to_coarse[ftype])]
                frame = S.deflate_placement(S.base, placement)
                for i, sub in enumerate(fine_base[ftype]):
                    tiles.append((sub, (("subtile", i, ftype),) + tail, geo.compose(frame, d["placement"][i])))
                return
            d = diagrams[(S.meta, S.to_coarse[ftype])]
            frame = S.deflate_placement(S.meta, placement)
            for i, sub in enumerate(fine_meta[ftype]):
                descend(level - 1, sub, geo.compose(frame, d["placement"][i]), (("subtile", i, ftype),) + tail)

        descend(depth, top, identity, ())
        out["tiles"] += len(tiles)
        placements = {}
        edge_owner = {}
        polys = []
        for base_type, tail, (r, o) in tiles:
            # Physical positions throughout: a formal position (one coordinate per shape
            # parameter) is specialised to the true shape by summing its coordinates. Two formal
            # positions that differ could coincide physically, so matching by formal tuples would
            # not be a comparison of positions.
            pkey = (base_type, r, specialise(geo, o))
            if pkey in placements:
                out["bad"].append(("two tiles at one placement", top, tail, placements[pkey]))
            placements[pkey] = tail
            proto, _ = S.tile_outline(base_type)
            pts = [specialise(geo, geo.vadd(o, geo.vrot(q, r))) for q in proto]
            polys.append((pts, tail))
            for e in range(len(pts)):
                key = (pts[e], pts[(e + 1) % len(pts)])
                if key in edge_owner:
                    out["bad"].append(("two tiles own one directed edge", top, tail, edge_owner[key]))
                edge_owner[key] = ((("edge", e, base_type),) + tail)
        out["edges"] += len(edge_owner)
        # orientation of every tile, and the sum of the tile corners at every vertex all of whose
        # edges are shared (floating point from exact positions; vertices are matched exactly)
        angle, on_boundary = {}, set()
        for pts, tail in polys:
            c = [geo.K.to_complex(q) for q in pts]
            m = len(c)
            if shoelace(c) <= 0:
                out["bad"].append(("tile not anticlockwise", top, tail))
            for k in range(m):
                a = cmath.phase((c[k - 1] - c[k]) / (c[(k + 1) % m] - c[k])) % (2 * math.pi)
                angle[pts[k]] = angle.get(pts[k], 0.0) + math.degrees(a)
                if (pts[(k + 1) % m], pts[k]) not in edge_owner:
                    on_boundary.update((pts[k], pts[(k + 1) % m]))
        for q, a in angle.items():
            if q in on_boundary:
                if a > 360 + 1e-6:
                    out["bad"].append(("corners at a boundary vertex exceed 360 degrees", top, a))
            else:
                out["interior_vertices"] += 1
                if abs(a - 360) > 1e-6:
                    out["bad"].append(("corners at an interior vertex do not sum to 360 degrees", top, a))
        for (p0, p1), addr in edge_owner.items():
            partner = edge_owner.get((p1, p0))
            acc = accepted_partners(addr)
            out["accepted"] += len(acc)
            if partner is None:
                out["boundary"] += 1
                if acc:
                    out["bad"].append(("accepted on a boundary edge", top, addr))
            else:
                out["matched"] += 1
                if acc != {partner}:
                    out["bad"].append(("accepted set differs from the geometric neighbour", top, addr, len(acc)))
    return out


# ----------------------------------------------------------------- main


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    datadir, family = args[0], args[1]
    n_controls = int(sys.argv[sys.argv.index("--controls") + 1]) if "--controls" in sys.argv else 0
    S = System(datadir, family)
    geo = S.geo
    ok = True

    def report(label, bad, extra=""):
        nonlocal ok
        print(f"  {label}: {'ok' if not bad else 'FAIL'}{extra}" + (f"  {bad}" if bad else ""))
        ok &= not bad

    print(f"{family}: rotation order {S.n}; base edge types {S.params[S.base]}; metatile edge types {S.meta_etypes}; "
          f"the metatile shapes whose outlines close form a space of dimension {S.shape_dim}")
    if S.reflecting[S.meta]:
        report("R0 the deflation reflects: the basis shapes are real multiples of fixed roots of unity",
               [] if S.basis_real else ["basis not real"])

    tiles = [t for L in (S.base, S.meta) for t in S.g["layers"][L]["tiles"]]
    report(f"R1 every tile outline closes in the general shapes ({len(tiles)} tiles)",
           [t for t in tiles if not S.tile_outline(t)[1]])
    for L in (S.base, S.meta):
        report(f"R2 the deflation into {L} acts linearly on positions (all {len(S.edgedefl[L])} edge types agree)", S.lin_bad[L])

    diagrams = {}
    for L in (S.base, S.meta):
        bad_j, bad_adj, bad_kind, bad_misc, n_entries = [], [], [], [], 0
        for t in S.g["layers"][S.meta]["tiles"]:
            d = S.diagram(L, t)
            diagrams[(L, t)] = d
            if d["errors"] or not d["closed"]:
                bad_misc.append((t, d["errors"], d["closed"]))
                continue
            verts, _ = S.tile_outline(t)
            for k, v in enumerate(verts):
                if S.deflate_placement(L, (0, v))[1] != d["junctions"][k]:
                    bad_j.append((t, k))
            table = S.coarse["layers"][L]["adjacency"][t]
            full = dict(table)
            full.update({v: k for k, v in table.items()})
            for x, y in full.items():
                n_entries += 1
                if x not in d["endpoints"] or y not in d["endpoints"]:
                    bad_adj.append((t, x, y, "missing"))
                    continue
                if d["endpoints"][x] != d["endpoints"][y][::-1]:
                    bad_adj.append((t, x, y))
                if d["kinds"][x] != (d["kinds"][y][0], -d["kinds"][y][1]):
                    bad_kind.append((t, x, y))
            missing = set(d["endpoints"]) - set(full)
            if missing:
                bad_adj.append((t, "sub-edges not in the table", sorted(missing)[:4]))
            out = [S.true_complex(L, p) for p in d["outline"][:-1]]
            area = shoelace(out)
            sub_area = 0.0
            for st, (r, o) in d["placement"].items():
                proto, _ = S.tile_outline(S.g["layers"][L]["subtiles"][t][st])
                sub_area += shoelace([S.true_complex(L, geo.vadd(o, geo.vrot(q, r))) for q in proto])
            if abs(abs(area) - abs(sub_area)) > 1e-9 * max(1.0, abs(area)):
                bad_misc.append((t, "area", area, sub_area))
        report(f"R3 diagrams into {L}: every subtile placed, outline closes, areas add up under the true shapes", bad_misc)
        report(f"R3 diagrams into {L}: the image of each vertex of the parent is the matching point of the diagram", bad_j)
        report(f"R4 diagrams into {L}: every entry of the library's adjacency table is a pair of coincident edges ({n_entries} entries)", bad_adj[:6])
        report(f"R4 diagrams into {L}: paired edges have one edge type and opposite senses", bad_kind[:6])

    bad = []
    for L in (S.base, S.meta):
        for t, subs in S.fine["layers"][L]["subtiles"].items():
            ct = S.to_coarse[t]
            if [S.to_coarse[s] for s in subs] != S.g["layers"][L]["subtiles"][ct]:
                bad.append((L, t, "subtiles"))
            if S.fine["layers"][L]["adjacency"][t] != S.coarse["layers"][L]["adjacency"][ct]:
                bad.append((L, t, "adjacency"))
    report("R5 the refined system is the unrefined one with tiles renamed (subtile lists and adjacency tables)", bad)

    if not ok:
        print(f"  {family}: SOME CHECK FAILED (the recogniser was not examined)")
        return False

    start, states, accepting, trans = load_recogniser(S.rec)
    print(f"  recogniser: {len(states)} states, {len(accepting)} accepting, {len(trans)} transitions")
    ok &= check_recogniser(S, diagrams, start, states, accepting, trans, say=report)

    if n_controls:
        def first_failure(acc2, t2):
            log = []
            check_recogniser(S, diagrams, start, states, acc2, t2, info=False,
                             say=lambda label, bad, extra="": log.append((label.split()[0], bool(bad))))
            return next((name for name, failed in log if failed), "none")

        def tally(c):
            return ", ".join(f"{name} {n}" for name, n in sorted(c.items()))

        rng = random.Random(20261120)
        inner = [k for k, tr in enumerate(trans) if tr[0] != start]
        first = [k for k, tr in enumerate(trans) if tr[0] == start]
        others = sorted(states - {start})
        print("  controls (single corruptions of the recogniser; each must be rejected; counts are by the first check that fails):")
        for kind in ("redirect a transition to a random state", "redirect a start transition to a random state",
                     "make a random state accepting"):
            c = Counter()
            for _ in range(n_controls):
                t2, acc2 = list(trans), set(accepting)
                if kind.startswith("make"):
                    acc2.add(rng.choice([q for q in others if q not in accepting]))
                else:
                    k = rng.choice(inner if "start" not in kind else first)
                    src, a, b, dst = t2[k]
                    t2[k] = (src, a, b, rng.choice([q for q in others if q != dst]))
                c[first_failure(acc2, t2)] += 1
            print(f"    {kind}, {n_controls} trials: {tally(c)}")
            ok &= c["none"] == 0
        # the corruptions the bookkeeping checks cannot see: the new target has the same depth
        # class and the same pair of tile types as the old one
        types, after_one = {}, set()
        for (src, a, b, dst) in trans:
            types[dst] = (a[2], b[2])
            if src == start:
                after_one.add(dst)
        c = Counter()
        for k, (src, a, b, dst) in enumerate(trans):
            for q in others:
                if q != dst and types[q] == types[dst] and (q in after_one) == (dst in after_one):
                    t2 = list(trans)
                    t2[k] = (src, a, b, q)
                    c[first_failure(accepting, t2)] += 1
        print(f"    redirect a transition to another state of the same depth class and tile types, all {sum(c.values())}: {tally(c)}")
        ok &= c["none"] == 0

        # the frame map: where the deflation reflects, each of four other rules for the frame of a
        # deflated placement must make (T) fail
        if S.reflecting[S.meta]:
            def altered(kind):
                def frame(L, p):
                    if not S.reflecting[L]:
                        return System.deflate_placement(S, L, p)
                    if kind == "conjugation before the linear part":
                        return ((-p[0]) % S.n, S.apply_lin(L, S.vconj(p[1])))
                    o = S.apply_lin(L, p[1])
                    return (p[0] if kind in ("rotation not negated", "no reflection") else (-p[0]) % S.n,
                            o if kind in ("no conjugation", "no reflection") else S.vconj(o))
                return frame

            for kind in ("rotation not negated", "no conjugation", "no reflection", "conjugation before the linear part"):
                S.deflate_placement = altered(kind)
                failed = {}
                check_recogniser(S, diagrams, start, states, accepting, trans, info=False,
                                 say=lambda label, bad, extra="": failed.update(
                                     {label.split()[0]: int(extra.split("[")[1].split()[0])} if bad and "[" in extra else {}))
                del S.deflate_placement
                print(f"    the frame map of the reflecting deflation altered ({kind}): T fails on {failed.get('T', 0)} "
                      f"transitions, G on {failed.get('G', 0)}")
                ok &= failed.get("T", 0) > 0

        # the shapes: with every metatile edge taken as the path of base edges it bounds (one
        # parameter for each base edge type, in place of the closing shapes), the deflation into the
        # metatile layer must fail to be linear
        if S.shape_dim > S.dim[S.base]:
            names = sorted(S.edgedefl[S.meta])
            small = {e: S.edge_path(S.base, e) for e in names}

            def small_path(e):
                pos = geo.vzero(S.dim[S.base])
                for styp, _sense, srot in S.edgedefl[S.meta][e]:
                    pos = geo.vadd(pos, geo.vrot(small[styp], srot))
                return pos

            _, disagree = solve_linear_map(geo, [(small[e], small_path(e)) for e in names], S.dim[S.base], S.dim[S.base])
            print(f"    metatile edges taken as the paths of base edges they bound ({S.dim[S.base]} "
                  f"parameter{'' if S.dim[S.base] == 1 else 's'} in place of {S.shape_dim}): the deflation into {S.meta} is "
                  + (f"not linear, edge types {[names[i] for i in disagree]} disagree" if disagree else "linear (NOT DETECTED)"))
            ok &= bool(disagree)

    if "--patch" in sys.argv:
        for depth in range(1, int(sys.argv[sys.argv.index("--patch") + 1]) + 1):
            r = patch_comparison(S, diagrams, start, accepting, trans, depth)
            report(f"P  {depth}-fold deflations placed by the diagrams: {r['tiles']} tiles, {r['edges']} tile edges, "
                   f"{r['matched']} shared with another tile, {r['boundary']} on the boundary; recogniser accepts "
                   f"{r['accepted']} pairs; no two tiles share a placement or a directed edge, the two sets of pairs agree, "
                   f"every tile is anticlockwise and the corners sum to 360 degrees at each of {r['interior_vertices']} interior vertices",
                   r["bad"][:3])

    print(f"  {family}: {'ALL CHECKS PASS' if ok else 'SOME CHECK FAILED'}")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
