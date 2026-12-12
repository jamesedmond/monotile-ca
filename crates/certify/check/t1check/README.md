# t1check: soundness of the neighbour recogniser

Appendix D of the certificates paper, "Soundness": every pair of addresses the recogniser accepts
names two tiles that sit edge to edge along the named edges. The theorem asks for a label on every
state of the recogniser, the placement of its second tile relative to its first, such that the
labels satisfy (S1) to (S4). This program finds the labels and verifies the conditions.

From the repository root, after the export (see `../README.md`):

```
python3 crates/certify/check/t1check/t1check.py out/automata hat --controls 200 --patch 5
python3 crates/certify/check/t1check/t1check.py out/automata spectre --controls 200 --patch 5
```

It needs Python 3.11 or later, or an earlier Python 3 with the `tomli` package, and exits non-zero
if any check fails. The check itself takes under a second; the controls and the patch comparison
add 10 to 20 minutes for each tiling.

What it does:

- rebuilds the geometric deflation diagrams from the library's source description and compares
  them with every entry of the library's adjacency tables;
- labels the accepting states with the identity and every other state with the label that (S3)
  forces from one of its successors, then verifies (S3) on every transition and (S4) on every
  start transition;
- `--controls N`: corrupts the recogniser, N random trials in each of three ways, and every
  redirection of a transition to another state of the same depth and tile types; each must be
  rejected. Which random trials are made depends on the export's numbering of states, so their
  tally by first failing check differs from one export to the next; the redirections are all made,
  and their tally does not. Two further controls: where the deflation reflects (the spectre), four
  other rules for the frame of a deflated placement (rotation not negated; no conjugation; no
  reflection; conjugation before the linear part), each of which must make (S3) fail; and the
  smaller family of metatile shapes in which every metatile edge is the path of base edges it
  bounds, for which the deflation must fail to be linear;
- `--patch N`: places every base tile of the N-fold deflation of each metatile by the diagrams,
  finds the pairs of tiles placed edge to edge from their physical positions alone, and compares
  that set with the set of pairs the recogniser accepts; also checks that no two tiles share a
  placement or a directed edge and that the corners sum to 360 degrees at every interior vertex.

The output names the checks by working names. R0 to R5 concern the rebuilt diagrams; R4 is the
comparison with the library's adjacency tables. L0 is the condition of the theorem on the form of
the recogniser, L1 and L2 are (S1), L3 and L4 are (S2) and the existence of the labels, T is (S3)
and G is (S4).

Positions, placements, labels and the checks on them are in exact rational arithmetic over
Q(zeta). Floating point is used in three places, none of which the theorem depends on: an area
comparison, the comparison of each exact edge vector with the library's floating-point rendering,
and the tile orientations and corner sums of `--patch`.
