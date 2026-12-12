#!/usr/bin/env python3
"""Reviewer's corruption experiments against gcheck (and the label check of t1check, and trcheck's set checks).

Imports the programs under review read-only, to see how THEY respond; nothing in the repository is written.

usage: corrupt.py DATADIR (hat|spectre)
"""
import copy
import os
import sys
from collections import Counter, deque

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
for d in ("gcheck", "t1check", "trcheck"):
    sys.path.insert(0, os.path.join(REPO, d))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gcheck  # noqa: E402
import t1check  # noqa: E402
import trcheck  # noqa: E402
import indep  # noqa: E402


def depth_classes(start, trans):
    out = {}
    for tr in trans:
        out.setdefault(tr[0], []).append(tr)
    depth = {start: 0}
    queue = deque([start])
    while queue:
        q = queue.popleft()
        for tr in out.get(q, []):
            nd = min(depth[q] + 1, 2)
            if tr[3] not in depth:
                depth[tr[3]] = nd
                queue.append(tr[3])
            else:
                assert depth[tr[3]] == nd
    return depth


def rebuild_T(start, accepting, trans):
    """Transducer of a recogniser by trcheck's construction; returns gcheck's (t_start, t_acc, t_trans) and set stats."""
    r_trans = {}
    for (src, a, b, dst) in trans:
        r_trans.setdefault(src, []).append((gcheck.sym_str(a), gcheck.sym_str(b), dst))
        r_trans.setdefault(dst, [])
    built = trcheck.rebuild(start, r_trans)
    if built is None:
        return None, "pending output diverges"
    b_start, b_trans = built
    num = {s: i for i, s in enumerate(b_trans)}
    t_acc = {num[s] for s in b_trans if any(r in accepting for r, _ in s)}
    t_trans = {num[s]: {a: (num[d], o) for a, (d, o) in m.items()} for s, m in b_trans.items()}
    mixed = sum(1 for s in b_trans if len({r in accepting for r, _ in s}) != 1)
    a2 = sum(1 for s in b_trans if any(r in accepting for r, _ in s) and (len(s) != 1 or any(p for _, p in s)))
    lag = max(len(p) for s in b_trans for _, p in s)
    k_bad = sum(1 for q in t_acc for a, (d, o) in t_trans[q].items() if d not in t_acc or o != (a,))
    return (num[b_start], t_acc, t_trans), dict(states=len(b_trans), A1_mixed=mixed, A2_bad=a2, max_pending=lag, K_bad=k_bad)


def run_all(label, S, diagrams, start, states, accepting, trans, alpha, cycle, T=None):
    print(f"--- {label}")
    n, bad = gcheck.symmetry_check(start, accepting, trans)
    print(f"    gcheck (Sym): {'ok' if not bad else 'FAIL'} [{n} pairs; {len(bad)} failures] {bad[:1]}")
    stats, bad, acc = gcheck.vertex_check(start, accepting, trans, alpha)
    print(f"    gcheck (V):   {'ok' if not bad else 'FAIL'} [{len(acc)} accepted chains; {stats['product states']} product states; "
          f"{len(bad)} failures] {Counter(b[0] for b in bad).most_common(3)}")
    info, bad = gcheck.connectivity_check(S, start, accepting, trans)
    print(f"    gcheck (Cn):  {'ok' if not bad else 'FAIL'} [{info['edges']}] {[(b[0], b[1]) for b in bad[:4]]}")
    if T is None:
        T, tstats = rebuild_T(start, accepting, trans)
        print(f"    transducer rebuilt from this recogniser (trcheck's construction): {tstats}")
    if T is not None:
        tried, failures, longest, loops = gcheck.edge_check(S, T, alpha, cycle)
        print(f"    gcheck (E):   {'ok' if not failures else 'FAIL'} [{tried} tried, longest {longest}, {len(loops)} never accept, {len(failures) - len(loops)} other failures]")
    log = []
    ok = t1check.check_recogniser(S, diagrams, start, states, accepting, trans, info=False,
                                  say=lambda lab, bad, extra="": log.append((lab.split()[0], bool(bad))))
    print(f"    t1check label check: {'passes' if ok else 'REJECTS'} {[n for n, f in log if f]}")
    # reviewer's own versions
    R = {q: {} for q in states}
    for (src, a, b, dst) in trans:
        R[src][(a, b)] = dst
    kinds, total, acc2, viol = indep.v_check(start, accepting, R, alpha)
    counts, rep, cbad = indep.cn_check(start, accepting, R, S.fine["layers"][S.base]["subtiles"], S.fine["layers"][S.meta]["subtiles"])
    edges = {t: S.fine["tiles"][t]["edges"] for t in S.fine["layers"][S.base]["tiles"]}
    tot = indep.tot_check(start, R, edges, S.fine["layers"][S.base]["subtiles"], S.fine["layers"][S.meta]["subtiles"])
    print(f"    reviewer: (V) violations {len(viol)} {Counter(v[0] for v in viol).most_common(3)}; (Cn) not connected {len(cbad)}; "
          f"(Tot) stuck {tot[1]}, illegal {tot[2]}; (P) primitive power {indep.primitive_power(S.fine['layers'][S.meta]['subtiles'])}")


def doubled_world(S, diagrams, start, trans, flip=None, accepting=()):
    """Every metatile-in-metatile child gets a ghost twin at the same placement.

    A pair is read only if the ghost bits of its two symbols agree, except (flip=(t, i, j)) that on entering
    acceptance on children i, j of t the bits must differ. Returns (S2, diagrams2, trans2).
    """
    S2 = copy.copy(S)
    S2.fine = copy.deepcopy(S.fine)
    kids = S2.fine["layers"][S.meta]["subtiles"]
    m = {t: len(c) for t, c in kids.items()}
    for t in kids:
        kids[t] = kids[t] + kids[t]
    d2 = {}
    for (L, t), d in diagrams.items():
        d = dict(d)
        if L == S.meta:
            p = dict(d["placement"])
            k = len(p)
            for i in range(k):
                p[i + k] = p[i]
            d["placement"] = p
        d2[(L, t)] = d
    depth = depth_classes(start, trans)

    def ghost(s):
        return (s[0], s[1] + m[s[2]], s[2])

    t2 = []
    for (src, a, b, dst) in trans:
        if depth[src] < 2:
            t2.append((src, a, b, dst))
            continue
        if flip == "all" and dst in accepting and src not in accepting:
            t2.append((src, a, ghost(b), dst))
            t2.append((src, ghost(a), b, dst))
        elif flip and flip != "all" and a[2] == flip[0] == b[2] and {a[1], b[1]} == {flip[1], flip[2]}:
            t2.append((src, a, ghost(b), dst))
            t2.append((src, ghost(a), b, dst))
        else:
            t2.append((src, a, b, dst))
            t2.append((src, ghost(a), ghost(b), dst))
    return S2, d2, t2


def main():
    datadir, family = sys.argv[1], sys.argv[2]
    S = t1check.System(datadir, family)
    start, states, accepting, trans = t1check.load_recogniser(S.rec)
    T = trcheck.load_transducer(f"{datadir}/{family}-transducer.toml")
    alpha, _ = gcheck.polygon_checks(S)
    cycle = gcheck.NESTS[family]
    diagrams = {(L, t): S.diagram(L, t) for L in (S.base, S.meta) for t in S.g["layers"][S.meta]["tiles"]}

    run_all("baseline (the exported automata)", S, diagrams, start, states, accepting, trans, alpha, cycle, T=T)
    run_all("baseline, transducer rebuilt", S, diagrams, start, states, accepting, trans, alpha, cycle)

    # ---- X1: index conventions of the corner angles
    print("--- X1 corner-angle conventions (gcheck.vertex_check with altered angle tables)")
    for name, f in (("angle of vertex j taken from vertex j+1", lambda a: a[1:] + a[:1]),
                    ("angle of vertex j taken from vertex j-1", lambda a: a[-1:] + a[:-1]),
                    ("angles in reverse order", lambda a: a[::-1]),
                    ("angles as exterior (12 - a)", lambda a: [12 - x for x in a])):
        a2 = {t: f(list(v)) for t, v in alpha.items()}
        stats, bad, acc = gcheck.vertex_check(start, accepting, trans, a2)
        print(f"    {name}: {'passes' if not bad else 'fails'} [{len(bad)} failures, {len(acc)} accepted chains]")
    if family == "hat":
        a2 = {"hat": alpha["antihat"], "antihat": alpha["hat"]}
        stats, bad, acc = gcheck.vertex_check(start, accepting, trans, a2)
        print(f"    hat and antihat angle tables exchanged: {'passes' if not bad else 'fails'} [{len(bad)} failures]")
    R = {q: {} for q in states}
    for (src, a, b, dst) in trans:
        R[src][(a, b)] = dst
    kinds, total, acc2, viol = indep.v_check(start, accepting, R, alpha, walk=-1)
    print(f"    reviewer's (V) walking the other way (b_i = f_i - 1): {len(viol)} violations, {len(acc2)} accepted chains")

    # ---- X2: (E) and transducer states that cannot read the nest's symbol
    print("--- X2 (E) with transitions on the nest's symbol removed from the transducer")
    t_start, t_acc, t_trans = T
    sig = gcheck.sym_str(cycle[0])
    have = [q for q in t_trans if sig in t_trans[q] and q not in t_acc]
    passed = 0
    for q in have:
        tt = {s: dict(m) for s, m in t_trans.items()}
        del tt[q][sig]
        tried, failures, longest, loops = gcheck.edge_check(S, (t_start, t_acc, tt), alpha, cycle)
        passed += not failures
    print(f"    one non-accepting state's transition on {sig} deleted, all {len(have)}: gcheck (E) still reports ok in {passed}")
    tt = {s: {a: v for a, v in m.items() if a != sig} for s, m in t_trans.items()}
    tried, failures, longest, loops = gcheck.edge_check(S, (t_start, t_acc, tt), alpha, cycle)
    print(f"    every transition on {sig} deleted: gcheck (E) {'ok' if not failures else 'FAIL'} [{tried} tried, {len(failures)} failures]")
    # a nest symbol that no state reads at all
    # (the reviewer's third probe, a nest symbol with child index 99, is not a legal cycle and is
    # now refused before (E) is run; it is omitted here)

    # ---- X3: the doubled world (two sheets, never joined): (G) false, only (Cn) can see it
    S2, d2, t2 = doubled_world(S, diagrams, start, trans)
    run_all("X3 doubled world: every metatile child has a ghost twin at the same placement, bits must agree",
            S2, d2, start, states, accepting, t2, alpha, cycle)

    # ---- X5: ghost bits differ across EVERY pair of siblings (connected wherever a sibling graph has an odd cycle)
    S5, d5, t5 = doubled_world(S, diagrams, start, trans, flip="all", accepting=accepting)
    run_all("X5 doubled world with the ghost bit flipped on every entry into acceptance", S5, d5, start, states, accepting, t5, alpha, cycle)

    # ---- X4: branched double cover: bits must differ across one pair of siblings
    kids = S.fine["layers"][S.meta]["subtiles"]
    joined = sorted({(a[2], min(a[1], b[1]), max(a[1], b[1])) for (src, a, b, dst) in trans
                     if dst in accepting and src not in accepting and a[2] == b[2] and a[1] != b[1] and a[2] in kids
                     and depth_classes(start, trans)[src] == 2})
    print(f"    ({len(joined)} sibling pairs (type, i, j) enter acceptance in the metatile layer)")
    tally = Counter()
    for k, fl in enumerate(joined):
        S4, d4, t4 = doubled_world(S, diagrams, start, trans, flip=fl)
        if k == 0:
            run_all(f"X4 branched double cover: ghost bits differ across children {fl[1]}, {fl[2]} of {fl[0]}",
                    S4, d4, start, states, accepting, t4, alpha, cycle)
        n, bad_s = gcheck.symmetry_check(start, accepting, t4)
        _, bad_v, _ = gcheck.vertex_check(start, accepting, t4, alpha)
        _, bad_c = gcheck.connectivity_check(S4, start, accepting, t4)
        ok = t1check.check_recogniser(S4, d4, start, states, accepting, t4, info=False)
        tally[("Sym " if bad_s else "") + ("V " if bad_v else "") + ("Cn " if bad_c else "") + ("labels" if not ok else "") or "NONE"] += 1
    print(f"--- X4 over all {len(joined)} sibling pairs, by the checks that fail: {dict(tally)}")


if __name__ == "__main__":
    main()
