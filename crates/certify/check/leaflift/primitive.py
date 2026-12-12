#!/usr/bin/env python3
"""Is the metatile substitution primitive on the library's refined types?

Used by the converse half of the lemma "every legal ball is a leaf" (Section 3.1 of the
certificates paper): a tiling that is a union of nested supertiles must contain supertiles of every
type at every level. Reads the fine combinatorial system written by the export (see ../README.md).

    python3 crates/certify/check/leaflift/primitive.py out/automata

Prints, for the hat and the spectre, the first power of the child-count matrix (parent type by
child type, context variants kept apart) whose entries are all positive. Exits non-zero if no
power up to 50 is positive or if some type is never a child. Expected: hat 3, spectre 2.
"""
import sys

try:
    import tomllib
except ImportError:
    import tomli as tomllib


def first_positive_power(sub):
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
            return types, k
        p = [[sum(p[i][l] * m[l][j] for l in range(n)) for j in range(n)] for i in range(n)]
    return types, None


def main():
    data = sys.argv[1]
    ok = True
    for name in ("hat", "spectre"):
        with open(f"{data}/{name}-cs-fine.toml", "rb") as f:
            layers = tomllib.load(f)["layers"]
        meta = [k for k, v in layers.items() if v.get("parent") == k]
        assert len(meta) == 1, meta
        sub = layers[meta[0]]["subtiles"]
        types, k = first_positive_power(sub)
        orphans = [t for t in types if not any(t in ch for ch in sub.values())]
        print(f"{name}: {len(types)} types; first all-positive power {k}; types never a child: {orphans}")
        ok = ok and k is not None and not orphans
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
