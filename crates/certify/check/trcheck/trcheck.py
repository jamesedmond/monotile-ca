#!/usr/bin/env python3
"""trcheck: the transducer against the recogniser it is built from.

usage: trcheck.py DATADIR (hat|spectre) [--controls]

DATADIR is the output of the export (see ../README.md): NAME-recogniser.toml is the
library's neighbour recogniser R, a deterministic automaton over pairs (a, b) of edge-address
symbols, and NAME-transducer.toml is the transducer T the atlas runs.

The program rebuilds a transducer from R by its own implementation of the construction of
Tatham's Algorithm "determinise", keeping what the library discards: each state is a set of
pairs (recogniser state, pending output). It then checks

  (M)  the rebuilt machine and T are the same machine up to the numbering of states: same
       transitions, same output strings, and a state of T accepting exactly when its set contains
       an accepting recogniser state;
  (A1) no set contains both an accepting and a non-accepting recogniser state;
  (A2) every set containing an accepting recogniser state is a single pair with nothing pending;
  (L)  the longest pending string (the lag, T3), read from the sets and, separately, computed on
       T alone as input length minus output length;
  (K)  on T alone: every transition out of an accepting state goes to an accepting state and
       outputs exactly its input symbol (T4);
  (R)  on R alone: every transition out of an accepting state is on an identical pair and goes
       to an accepting state.

Symbols are compared as strings, exactly as the library writes them. Nothing here is numerical.
Exits non-zero if any check fails.
"""
import sys
from collections import Counter, deque

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib

MAX_PENDING = 12  # a rebuild whose pending output grows past this is reported as divergent


def load_recogniser(path):
    """(start, accepting set, {state: [(a, b, dst), ...]})."""
    with open(path, "rb") as f:
        rec = tomllib.load(f)
    assert rec["filetype"] == "sgt-tiling-recogniser", rec["filetype"]
    trans, accepting = {}, set()
    for q, d in rec["states"].items():
        q = int(q)
        if d.get("accepting"):
            accepting.add(q)
        out = []
        for sym, dst in d.get("transitions", {}).items():
            parts = sym.split("):(")
            assert len(parts) == 2, sym
            out.append((parts[0] + ")", "(" + parts[1], dst))
        trans[q] = out
    for q in list(trans):
        for _, _, dst in trans[q]:
            assert dst in trans, f"recogniser transition to an undeclared state {dst}"
    return rec["start"], accepting, trans


def load_transducer(path):
    """(start, accepting set, {state: {a: (dst, (output, ...))}})."""
    with open(path, "rb") as f:
        tr = tomllib.load(f)
    assert tr["filetype"] == "sgt-tiling-transducer", tr["filetype"]
    trans, accepting = {}, set()
    for q, d in tr["states"].items():
        q = int(q)
        if d.get("accepting"):
            accepting.add(q)
        trans[q] = {a: (t["dest"], tuple(t["output"])) for a, t in d.get("transitions", {}).items()}
    for q in list(trans):
        for dst, _ in trans[q].values():
            assert dst in trans, f"transducer transition to an undeclared state {dst}"
    return tr["start"], accepting, trans


def canonical_order(start, successors):
    """The states in an order that does not depend on how an export numbers them: breadth first
    from the start state, where successors(q) lists the destinations of q's transitions taken in
    the order of the printed form of their symbols."""
    order, seen, i = [start], {start}, 0
    while i < len(order):
        for dst in successors(order[i]):
            if dst not in seen:
                seen.add(dst)
                order.append(dst)
        i += 1
    return order


def fingerprint(t_start, t_accepting, t_trans):
    """A fingerprint of the transducer that does not depend on the numbering of its states.

    The same definition as `certify::ctx::transducer_fingerprint` (crates/certify), which the
    certificate programs print for the transducer they build: states renumbered breadth first from
    the start, input symbols in the order of their printed form; one line `S id A|N` per state and
    one line `T symbol > destination : outputs` per transition; 64-bit FNV-1a of the UTF-8 text.
    """
    ids, order, text = {t_start: 0}, [t_start], []
    i = 0
    while i < len(order):
        s = order[i]
        i += 1
        text.append(f"S {ids[s]} {'A' if s in t_accepting else 'N'}\n")
        for a in sorted(t_trans[s]):
            dst, out = t_trans[s][a]
            if dst not in ids:
                ids[dst] = len(ids)
                order.append(dst)
            text.append(f"T {a} > {ids[dst]} : {' '.join(out)}\n")
    h = 0xCBF29CE484222325
    for b in "".join(text).encode():
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def common_prefix(strings):
    it = iter(strings)
    p = next(it)
    for s in it:
        n = 0
        while n < len(p) and n < len(s) and p[n] == s[n]:
            n += 1
        p = p[:n]
    return p


def expand(src, r_trans):
    """The transitions out of one set: {a: (destination set, output)}."""
    by_input = {}
    for r, pending in src:
        for a, b, r2 in r_trans[r]:
            by_input.setdefault(a, set()).add((r2, pending + (b,)))
    out = {}
    for a, proto in by_input.items():
        p = common_prefix([pending for _, pending in proto])
        out[a] = (frozenset((r, pending[len(p):]) for r, pending in proto), p)
    return out


def rebuild(r_start, r_trans):
    """The construction, from R alone.

    A state is a frozenset of (recogniser state, pending output tuple). Returns (start, {state:
    {a: (dst, output)}}), or None if a pending string grows past MAX_PENDING.
    """
    start = frozenset({(r_start, ())})
    trans = {}
    queue = deque([start])
    while queue:
        src = queue.popleft()
        if src in trans:
            continue
        out = expand(src, r_trans)
        for dst, _ in out.values():
            if any(len(pending) > MAX_PENDING for _, pending in dst):
                return None
            if dst not in trans:
                queue.append(dst)
        trans[src] = out
    return start, trans


def compare(b_start, b_out, r_accepting, t_start, t_accepting, t_trans):
    """Is the rebuilt machine the transducer, up to numbering? Returns (None, mapping) or (reason, None).

    b_out(set) gives the transitions out of a set. The walk visits every set reachable from the
    start unless it stops at a difference, so a pass covers the whole rebuilt machine.
    """
    to_t = {b_start: t_start}
    seen_t = {t_start}
    queue = deque([b_start])
    while queue:
        src = queue.popleft()
        q = to_t[src]
        mine, theirs = b_out(src), t_trans[q]
        if set(mine) != set(theirs):
            return f"input symbols differ at transducer state {q}", None
        # (M)'s accepting clause, as the library applies it: accepting exactly when the set
        # contains an accepting recogniser state. Mixed sets are rejected separately by (A1).
        has_acc = any(r in r_accepting for r, _ in src)
        if has_acc and q not in t_accepting:
            return f"transducer state {q} should be accepting", None
        if not has_acc and q in t_accepting:
            return f"transducer state {q} should not be accepting", None
        for a, (dst, output) in mine.items():
            q2, output2 = theirs[a]
            if output != output2:
                return f"output differs at transducer state {q} on {a}", None
            if dst in to_t:
                if to_t[dst] != q2:
                    return f"destination differs at transducer state {q} on {a}", None
            else:
                if q2 in seen_t:
                    return f"destination differs at transducer state {q} on {a}", None
                to_t[dst] = q2
                seen_t.add(q2)
                queue.append(dst)
    if seen_t != set(t_trans):
        return f"{len(set(t_trans) - seen_t)} transducer states are not matched", None
    return None, to_t


def lag_on_transducer(t_start, t_trans):
    """Lag = symbols read minus symbols written, computed on T alone. Returns ({state: lag}, well_defined)."""
    lag = {t_start: 0}
    queue = deque([t_start])
    ok = True
    while queue:
        q = queue.popleft()
        for dst, output in t_trans[q].values():
            v = lag[q] + 1 - len(output)
            if dst in lag:
                ok &= lag[dst] == v
            else:
                lag[dst] = v
                queue.append(dst)
    return lag, ok


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2 or args[1] not in ("hat", "spectre"):
        sys.exit(__doc__)
    data, name = args
    controls = "--controls" in sys.argv
    r_start, r_accepting, r_trans = load_recogniser(f"{data}/{name}-recogniser.toml")
    t_start, t_accepting, t_trans = load_transducer(f"{data}/{name}-transducer.toml")
    ok = True

    def report(label, passed, detail=""):
        nonlocal ok
        ok &= bool(passed)
        print(f"  {'pass' if passed else 'FAIL'}  {label}{': ' + detail if detail else ''}")

    n_rt = sum(len(v) for v in r_trans.values())
    n_tt = sum(len(v) for v in t_trans.values())
    print(f"{name}: transducer fingerprint {fingerprint(t_start, t_accepting, t_trans)} "
          f"(compare with `certify fingerprint`)")
    print(f"{name}: recogniser {len(r_trans)} states ({len(r_accepting)} accepting), {n_rt} transitions; "
          f"transducer {len(t_trans)} states ({len(t_accepting)} accepting), {n_tt} transitions")

    # (R) on the recogniser alone.
    bad = [(q, a, b, d) for q in r_accepting for a, b, d in r_trans[q] if a != b or d not in r_accepting]
    n_acc_trans = sum(len(r_trans[q]) for q in r_accepting)
    report("(R) accepting recogniser states move only on identical pairs, to accepting states",
           not bad, f"{n_acc_trans} transitions, {len(bad)} violations")

    built = rebuild(r_start, r_trans)
    if built is None:
        report("the rebuild terminates", False, f"pending output longer than {MAX_PENDING}")
        print("SOME CHECK FAILED")
        sys.exit(1)
    b_start, b_trans = built
    n_bt = sum(len(v) for v in b_trans.values())
    print(f"  rebuilt from the recogniser: {len(b_trans)} states, {n_bt} transitions")

    # (M)
    reason, to_t = compare(b_start, b_trans.__getitem__, r_accepting, t_start, t_accepting, t_trans)
    if reason is None and len(to_t) != len(b_trans):
        reason = "the rebuilt machine has states the walk did not reach"
    report("(M) rebuilt machine = transducer, state for state", reason is None,
           reason or f"{len(b_trans)} states, {n_bt} transitions, outputs and accepting states agree")

    # (A1), (A2), (L) on the sets.
    mixed = [s for s in b_trans if len({r in r_accepting for r, _ in s}) != 1]
    report("(A1) no set mixes accepting and non-accepting recogniser states", not mixed, f"{len(mixed)} mixed")
    acc_sets = [s for s in b_trans if any(r in r_accepting for r, _ in s)]
    bad = [s for s in acc_sets if len(s) != 1 or any(p for _, p in s)]
    report("(A2) every accepting set is one possibility with nothing pending", not bad,
           f"{len(acc_sets)} accepting sets, {len(bad)} violations")
    uneven = [s for s in b_trans if len({len(p) for _, p in s}) != 1]
    report("pending strings within a set have one length", not uneven, f"{len(uneven)} uneven")
    lag_sets = Counter(max(len(p) for _, p in s) for s in b_trans)
    sizes = Counter(len(s) for s in b_trans)
    print(f"  states by pending length: {dict(sorted(lag_sets.items()))}")
    print(f"  states by number of possibilities: {dict(sorted(sizes.items()))}")
    outlen = Counter(len(o) for v in t_trans.values() for _, o in v.values())
    print(f"  transducer transitions by output length: {dict(sorted(outlen.items()))}")

    # (L) on the transducer alone, and agreement with the sets.
    lag, well = lag_on_transducer(t_start, t_trans)
    report("(L) lag is a function of the transducer state", well and len(lag) == len(t_trans))
    lag_t = Counter(lag.values())
    agree = to_t is not None and all(lag[to_t[s]] == max(len(p) for _, p in s) for s in b_trans)
    report("(L) lag on the transducer = pending length in the matched set", agree)
    report("(L) lag at most 2 (T3)", max(lag.values()) <= 2 and min(lag.values()) >= 0,
           f"states by lag {dict(sorted(lag_t.items()))}")
    report("(L) accepting transducer states have lag 0", all(lag.get(q) == 0 for q in t_accepting))

    # (K) on the transducer alone.
    bad = [(q, a) for q in t_accepting for a, (d, o) in t_trans[q].items() if d not in t_accepting or o != (a,)]
    n_k = sum(len(t_trans[q]) for q in t_accepting)
    report("(K) accepting transducer states copy and stay accepting (T4)", not bad,
           f"{n_k} transitions, {len(bad)} violations")

    if controls:
        print("  controls (each must be detected by (M)):", flush=True)

        def detected(rt=None, tt=None, tacc=None):
            rt = rt if rt is not None else r_trans
            memo = {}

            def out(src):
                if src not in memo:
                    memo[src] = expand(src, rt)
                return memo[src]

            reason, _ = compare(b_start, out, r_accepting, t_start,
                                tacc if tacc is not None else t_accepting, tt if tt is not None else t_trans)
            return reason

        # 1. delete each recogniser transition
        miss = 0
        kinds = Counter()
        for q in r_trans:
            for i in range(len(r_trans[q])):
                rt = dict(r_trans)
                rt[q] = r_trans[q][:i] + r_trans[q][i + 1:]
                why = detected(rt=rt)
                miss += why is None
                kinds[(why or "none").split(" at ")[0]] += 1
        report(f"    delete one recogniser transition ({n_rt})", miss == 0, f"{n_rt - miss} detected; {dict(kinds)}")
        # 2. redirect each recogniser transition to the next state, in an order of the states that
        # is the same for every export (the library numbers them differently each time)
        miss = 0
        states = canonical_order(r_start, lambda q: [d for _, _, d in sorted(r_trans[q])])
        assert set(states) == set(r_trans), "a recogniser state is not reachable from the start"
        for q in r_trans:
            for i, (a, b, d) in enumerate(r_trans[q]):
                rt = dict(r_trans)
                d2 = states[(states.index(d) + 1) % len(states)]
                rt[q] = r_trans[q][:i] + [(a, b, d2)] + r_trans[q][i + 1:]
                miss += detected(rt=rt) is None
        report(f"    redirect one recogniser transition ({n_rt})", miss == 0, f"{n_rt - miss} detected")
        # 3. redirect each transducer transition to the next state, in the same kind of order
        miss = 0
        tstates = canonical_order(t_start, lambda q: [t_trans[q][a][0] for a in sorted(t_trans[q])])
        assert set(tstates) == set(t_trans), "a transducer state is not reachable from the start"
        for q in t_trans:
            for a, (d, o) in t_trans[q].items():
                tt = dict(t_trans)
                tt[q] = dict(t_trans[q])
                tt[q][a] = (tstates[(tstates.index(d) + 1) % len(tstates)], o)
                miss += detected(tt=tt) is None
        report(f"    redirect one transducer transition ({n_tt})", miss == 0, f"{n_tt - miss} detected")
        # 4. change each transducer output: drop the last symbol, or add the input symbol if empty
        miss = 0
        for q in t_trans:
            for a, (d, o) in t_trans[q].items():
                tt = dict(t_trans)
                tt[q] = dict(t_trans[q])
                tt[q][a] = (d, o[:-1] if o else (a,))
                miss += detected(tt=tt) is None
        report(f"    change one transducer output ({n_tt})", miss == 0, f"{n_tt - miss} detected")
        # 5. flip the accepting flag of each transducer state
        miss = 0
        for q in t_trans:
            miss += detected(tacc=t_accepting ^ {q}) is None
        report(f"    flip one accepting flag ({len(t_trans)})", miss == 0, f"{len(t_trans) - miss} detected")

    print("ALL CHECKS PASS" if ok else "SOME CHECK FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
