"""Self-gluing and multiple gluing, by R alone, to depth N; and the smallest features of the base polygons."""
import sys
try:
    import tomllib as tomli
except ImportError:
    import tomli
from collections import Counter
import indep
datadir, fam, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
start, F, R = indep.load_R(f"{datadir}/{fam}-recogniser.toml")
Rb = indep.by_first(R)
fine = tomli.load(open(f"{datadir}/{fam}-cs-fine.toml", "rb"))
base = fine["base_layer"]; meta = fine["layers"][base]["parent"]
bk, mk = fine["layers"][base]["subtiles"], fine["layers"][meta]["subtiles"]
selfg = 0; multi = Counter()
for top in sorted(mk):
    for t0, tail in indep.tile_addresses(top, N, bk, mk):
        nb = Counter()
        for e in range(14):
            acc = [bs for q, bs in indep.partners_R(start, F, Rb, t0, e, tail) if q in F]
            if acc:
                b = acc[0]
                if (b[0][2], b[1:]) == (t0, tail): selfg += 1
                nb[(b[0][2], b[1:])] += 1
        for v in nb.values(): multi[v] += 1
print(fam, "level", N, "edges glued to the same tile:", selfg, "; neighbouring pairs by number of shared edges:", dict(sorted(multi.items())))
