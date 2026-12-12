"""Product-state counts with and without gcheck's 'early' bits, in the reviewer's implementation."""
import sys
from collections import deque
import indep

datadir, fam = sys.argv[1], sys.argv[2]
start, F, R = indep.load_R(f"{datadir}/{fam}-recogniser.toml")
alpha = {t: indep.exact_angles(p) for t, p in indep.base_polygons(datadir, fam).items()}
Rb = indep.by_first(R)
chains = indep.first_symbol_chains(start, Rb, alpha)
tot_plain = tot_early = 0
early_hits = 0
for kind, tiles, fs, states in chains:
    k = len(states)
    t0, b0 = tiles[0]
    # early[i]: tile i+1 has the type and corner of tile 0 (only tiles that have a corner in the chain)
    e0 = tuple(tiles[i + 1][0] == t0 and tiles[i + 1][1] == b0 for i in range(k) if tiles[i + 1][1] is not None)
    init = (tuple(states), kind == "same", e0)
    seen = {init}
    plain = {init[:2]}
    queue = deque([init])
    while queue:
        qs, eq, early = queue.popleft()
        for i, fl in enumerate(early):
            if fl and all(q in F for q in qs[: i + 1]):
                early_hits += 1
        for x0 in Rb[qs[0]]:
            stack = [(0, x0, (), ())]
            while stack:
                i, xprev, new, ne = stack.pop()
                if i == k:
                    nxt = (new, eq and xprev == x0, ne)
                    plain.add(nxt[:2])
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append(nxt)
                    continue
                for b, dst in Rb[qs[i]].get(xprev, []):
                    stack.append((i + 1, b, new + (dst,), ne + ((early[i] and b == x0,) if i < len(early) else ())))
    tot_plain += len(plain)
    tot_early += len(seen)
print(fam, "product states without early bits", tot_plain, "with early bits", tot_early, "early returns found", early_hits,
      "; chains with some early flag set", sum(1 for kind, tiles, fs, states in chains if any(t[0] == tiles[0][0] and t[1] == tiles[0][1] for t in tiles[1:])))
