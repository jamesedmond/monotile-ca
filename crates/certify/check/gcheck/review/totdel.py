import sys, indep
try:
    import tomllib as tomli
except ImportError:
    import tomli
datadir, fam = sys.argv[1], sys.argv[2]
start, F, R = indep.load_R(f"{datadir}/{fam}-recogniser.toml")
fine = tomli.load(open(f"{datadir}/{fam}-cs-fine.toml", "rb"))
base = fine["base_layer"]; meta = fine["layers"][base]["parent"]
bk, mk = fine["layers"][base]["subtiles"], fine["layers"][meta]["subtiles"]
edges = {t: fine["tiles"][t]["edges"] for t in fine["layers"][base]["tiles"]}
n = caught = 0
for q in R:
    for key in list(R[q]):
        R2 = {s: dict(m) for s, m in R.items()}
        del R2[q][key]
        n += 1
        caught += indep.tot_check(start, R2, edges, bk, mk)[1] > 0
print(fam, "single deletions:", n, "failing (Tot) on the export:", caught)
