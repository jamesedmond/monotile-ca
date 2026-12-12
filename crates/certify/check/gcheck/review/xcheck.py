"""Reviewer's direct checks on the tiling X itself (the nest), by the transducer and the recogniser:
 - T agrees with R on every edge address of every supertile to depth N (corollary (i), (ii));
 - in X: every edge of every tile of S_n finds its partner after appending sigma; partners are mutual;
   every corner closes at 360 degrees on the same tile of X; the tiles of each supertile are joined;
 - which T states can follow an address with top type t_*, and whether each reads sigma;
 - joined pairs of children against the library's adjacency tables, as sets.
"""
import sys
from collections import Counter, defaultdict, deque
try:
    import tomllib as tomli
except ImportError:
    import tomli
import indep

datadir, fam, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
start, F, R = indep.load_R(f"{datadir}/{fam}-recogniser.toml")
tstart, TF, T = indep.load_T(f"{datadir}/{fam}-transducer.toml")
fine = tomli.load(open(f"{datadir}/{fam}-cs-fine.toml", "rb"))
base = fine["base_layer"]; meta = fine["layers"][base]["parent"]
bkids = fine["layers"][base]["subtiles"]; mkids = fine["layers"][meta]["subtiles"]
alpha = {t: indep.exact_angles(p) for t, p in indep.base_polygons(datadir, fam).items()}
Rb = indep.by_first(R)
sigma = indep.NEST[fam]
tstar = sigma[2]

def run_T(addr):
    q, out = tstart, []
    for a in addr:
        if a not in T[q]:
            return None, None
        q, o = T[q][a]
        out.extend(o)
    return q, tuple(out)

# 1. T against R
for L in range(1, N + 1):
    n = bad = 0
    for top in sorted(mkids):
        for t0, tail in indep.tile_addresses(top, L, bkids, mkids):
            for e in range(len(alpha[t0])):
                addr = (("edge", e, t0),) + tail
                runs = indep.partners_R(start, F, Rb, t0, e, tail)
                acc = [bs for q, bs in runs if q in F]
                q, out = run_T(addr)
                n += 1
                if q is None or (q in TF) != bool(acc) or (acc and (len(acc) != 1 or acc[0] != out)) or (not acc and not all(bs[:len(out)] == out for _, bs in runs)):
                    bad += 1
    print(f"  T against R, level {L}: {n} edge addresses, {bad} disagreements")

# 2. T states by (depth class, top type of the input); does every state after a top type t_* read sigma?
info = defaultdict(set)
seen = {(tstart, 0, None)}
queue = deque(seen)
while queue:
    q, d, typ = queue.popleft()
    info[q].add((d, typ))
    for a, (dst, o) in T[q].items():
        key = (dst, min(d + 1, 2), a[2])
        if key not in seen:
            seen.add(key); queue.append(key)
multi = [q for q, v in info.items() if len(v) != 1]
after = [q for q, v in info.items() if (2, tstar) in v]
print(f"  T states with more than one (depth class, input top type): {len(multi)}; states after an address of length >= 2 with top type {tstar}: {len(after)}; "
      f"of these without a transition on sigma: {sum(1 for q in after if sigma not in T[q])}; states with a transition on sigma: {sum(1 for q in T if sigma in T[q])}; "
      f"with sigma but not in that class: {sum(1 for q in T if sigma in T[q] and q not in after)}")

# 3. X itself
def canon(t0, tail):
    tail = list(tail)
    while len(tail) > 1 and tail[-1] == sigma:
        tail.pop()
    return (t0, tuple(tail))

for n in range(1, N):
    tiles = indep.tile_addresses(tstar, n, bkids, mkids)
    partner = {}
    jmax = 0
    stuck = 0
    for t0, tail in tiles:
        for e in range(len(alpha[t0])):
            addr = (("edge", e, t0),) + tail
            for j in range(0, 12):
                q, out = run_T(addr + (sigma,) * j)
                if q is None:
                    stuck += 1; break
                if q in TF:
                    jmax = max(jmax, j)
                    partner[(canon(t0, tail), e)] = (canon(out[0][2], out[1:]), out[0][1])
                    break
            else:
                stuck += 1
    # partners of partners (they may lie outside S_n: compute on demand)
    def partner_of(key):
        if key in partner:
            return partner[key]
        (t0, tail), e = key
        addr = (("edge", e, t0),) + tail
        for j in range(0, 12):
            q, out = run_T(addr + (sigma,) * j)
            if q is not None and q in TF:
                partner[key] = (canon(out[0][2], out[1:]), out[0][1])
                return partner[key]
        return None
    asym = sum(1 for key in list(partner) if partner_of(partner[key]) != key)
    closed = Counter(); bad = 0
    for t0, tail in tiles:
        c0 = canon(t0, tail)
        for b0 in range(len(alpha[t0])):
            cur, theta, k = (c0, b0), 0, 0
            while True:
                theta += alpha[cur[0][0]][cur[1]]
                k += 1
                p = partner_of(cur)
                if p is None or theta > 12:
                    bad += 1; break
                (u, f) = p
                nxt = (u, (f + 1) % len(alpha[u[0]]))
                if theta == 12:
                    if nxt == (c0, b0): closed[k] += 1
                    else: bad += 1
                    break
                if nxt == (c0, b0):
                    bad += 1; break
                cur = nxt
    # connectedness of S_n by partners inside S_n
    inside = {canon(t0, tail) for t0, tail in tiles}
    adj = defaultdict(set)
    for (a, e), (b, f) in partner.items():
        if a in inside and b in inside:
            adj[a].add(b); adj[b].add(a)
    s0 = next(iter(inside)); comp = {s0}; st = [s0]
    while st:
        v = st.pop()
        for w in adj[v]:
            if w not in comp: comp.add(w); st.append(w)
    print(f"  X, tiles of S_{n}: {len(tiles)} tiles; edges without a partner {stuck}; most sigma appended {jmax}; partners not mutual {asym}; "
          f"corners closing at 360 on the same tile by number of tiles {dict(sorted(closed.items()))}; corners failing {bad}; "
          f"S_{n} joined by partners inside it: {len(comp) == len(inside)}")

# 4. joined pairs against the adjacency tables, as sets
def table_pairs(layer):
    out = set()
    for t, table in fine["layers"][layer]["adjacency"].items():
        for x, y in table.items():
            if x.startswith("I.") and y.startswith("I."):
                i, j = int(x.split(".")[1]), int(y.split(".")[1])
                if i != j: out.add((t, min(i, j), max(i, j)))
    return out
Q = frozenset(R[start].values())
for level in (1, 2, 3):
    joined = {(a[2], min(a[1], b[1]), max(a[1], b[1])) for q in Q for (a, b), dst in R[q].items() if dst in F and a[2] == b[2] and a[1] != b[1]}
    tp = table_pairs(base if level == 1 else meta)
    print(f"  level {level}: joined {len(joined)}; table pairs {len(tp)}; joined not in table {len(joined - tp)}; table not joined {len(tp - joined)}")
    Q = frozenset(dst for q in Q for dst in R[q].values())
