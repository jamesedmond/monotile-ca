# gcheck: the placed tiles do not overlap

Appendix D of the certificates paper, "The placed tiles do not overlap": the tiles that the
library's substitution tables place have pairwise disjoint interiors. The paper calls this (G).

From the repository root, after the export (see `../README.md`):

```
python3 crates/certify/check/gcheck/gcheck.py out/automata hat --controls --patch 5 --overlap 5
python3 crates/certify/check/gcheck/gcheck.py out/automata spectre --controls --patch 5 --overlap 5
```

The program imports the geometry and the label check from `../t1check/t1check.py` and the
transducer loader and construction from `../trcheck/trcheck.py`. It needs Python 3.11 or later, or
an earlier Python 3 with the `tomli` package, and `numpy` for `--overlap` only. It exits non-zero
if any check fails. Without options a run takes a fraction of a second; with all three, 3 to 5
minutes for each tiling (the exact placement of the five-fold deflations takes most of it).

## The argument

Take one tiling X: the union of nested supertiles S_1 < S_2 < ..., all of one type, each the same
child of the next (hat: child 4 of F0; spectre: child 2 of Delta; the repeating part of the default
roots). Treat it as an abstract surface: one polygon for each tile address, glued along the pairs of
edges the recogniser accepts. Soundness (`../t1check`) says the placement map D puts glued edges on
top of each other. If the surface has no boundary, closes up at one full turn around every vertex
and is connected, then D is a covering of the plane, the plane is simply connected, so D is a
bijection and no two tiles overlap. Every supertile type occurs at every level inside X, which
gives (G).

Nothing here uses completeness (T2) or (G), so the argument is not circular: (G) is what
completeness needs.

## What the program checks

- (P) the base polygons are simple and anticlockwise and their corner angles are multiples of 30
  degrees between 90 and 270, all in exact arithmetic over Q(sqrt 3) (the turn at a vertex is the k
  for which the incoming edge, rotated by 30k degrees, is a positive multiple of the outgoing one);
  the substitution is primitive on the refined types; the nest is a legal cycle.
- What the theorem takes from the other programs, repeated on the same exported files: the label
  check of `t1check` (soundness), (Tot) (the recogniser reads every legal edge address and no
  other), and (M), (A2), (K) of `trcheck` (the transducer is the machine built from this
  recogniser, accepting sets are single with nothing pending, accepting states copy).
- (Sym) the accepted language is symmetric: R accepts (A, B) exactly when it accepts (B, A).
- (E) every edge of every tile of X is glued: from every state the transducer can be in after a
  legal edge address whose top type is the nest's, reading the nest's symbol again and again
  reaches an accepting state. The states are found by following legal addresses, not by looking
  for states that happen to have a transition on the symbol; a legal symbol the transducer cannot
  read is a failure.
- (V) every vertex closes at one full turn. Chains of accepted pairs around a corner are listed by
  their first symbols (which fix tile types, edges and so angles) and cut where the angles first
  reach or pass 360 degrees. Each is followed through a product of copies of R over every
  continuation. A state in which every pair is accepted must come from a chain that reaches exactly
  360 degrees on the first tile's type and the edge before the starting edge, with the last address
  equal to the first symbol for symbol, and with no earlier return to the first tile.
- (Cn) every supertile is connected: at every level the children of each type are joined by
  accepted pairs whose lowest common supertile is that parent. The set of states reached by strings
  of exactly n symbols repeats from n = 3, so levels 1, 2, 3 cover all.

Two comparisons with placed patches, not part of the argument:

- `--patch N`: corner chains found from exact physical positions in the N-fold deflations (the
  formal positions specialised to the true shape) must all be chains that (V) accepts.
- `--overlap N`: a floating-point scan; a grid of sample points inside every placed tile, tested
  against every tile with an overlapping bounding box. Its control slides one tile of each patch
  along an edge.

## Controls (`--controls`)

- (E) must fail for the repeating symbols of the tilings with a boundary between infinite
  supertiles (`../singular`) and for the cone root, child 0 of F0, and when the transition on the
  nest's symbol is deleted from any one non-accepting state.
- (V) must fail when any one corner angle is changed by 30 degrees.
- Single redirections and deletions of recogniser transitions, tallied by which of (Sym), (V), (Cn)
  fail. A redirection sends one transition to the next state in the order of a breadth-first
  search from the start state (as in `../trcheck`), so the tally is the same for every export. These three checks are not a complete test of the recogniser and do not see every
  corruption; the ones they miss are passed to the label check of `t1check` (every missed
  redirection is rejected; a deletion leaves soundness intact and is caught by (Tot) in
  `t2check`).

## review/

A second implementation, written for a review of the argument and of the program above.
`indep.py` imports nothing from the other programs and makes every check again from the exported
files. The others import `indep.py`:

```
python3 crates/certify/check/gcheck/review/indep.py out/automata hat --brute 3
python3 crates/certify/check/gcheck/review/corrupt.py out/automata hat
python3 crates/certify/check/gcheck/review/overlap_exact.py out/automata hat 5
python3 crates/certify/check/gcheck/review/xcheck.py out/automata hat 3
python3 crates/certify/check/gcheck/review/selfglue.py out/automata hat 3
python3 crates/certify/check/gcheck/review/early.py out/automata hat
python3 crates/certify/check/gcheck/review/totdel.py out/automata hat
```

- `corrupt.py` builds two recognisers for which (G) is false and runs them through `gcheck`, the
  label check and the construction of `trcheck`. In the first, every metatile has a second copy of
  each of its metatile children at the same placement, and a pair is accepted only within one set
  of copies: two tilings on top of each other, never joined. It passes everything except (Cn). In
  the second, on the spectre, the copies change places at every boundary between children; it
  passes everything except the clause of (V) that asks for the same address. So each of those two
  checks is needed, and each works. The program also deletes and redirects single transitions.
- `overlap_exact.py` is an exact overlap test, in integer arithmetic, of tiles placed by developing
  across accepted pairs: no overlap at depths 1 to 5.
- `xcheck.py` checks the tiling X directly to a given depth: the transducer against the
  recogniser, partners of every edge, corners, connectedness.
- `selfglue.py`, `early.py` and `totdel.py` are smaller counts used in the review: edges glued to
  their own tile, product states with and without the bits that record an early return, and the
  deletion control of (Tot).
