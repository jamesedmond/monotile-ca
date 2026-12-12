# Recorded output

The output of the commands of `../README.md`, `../leaflift/README.md`, `../singular/README.md` and
`../cocycle-frames/README.md`, run on the tree of release 1.3.0 on 12 December 2026 (macOS on
Apple silicon, Rust 1.96.0, Python 3.9.10 with `tomli`, `numpy` 1.26.0). The first line of each
file is the command.

| Files | Paper |
|---|---|
| `t2check.txt`, `t1check-*.txt` | Appendix D, the table of the recognizers' checks and the controls after it |
| `trcheck-*.txt` | Appendix D, the table of the transducers' checks |
| `gcheck-*.txt`, `corrupt-*.txt` | Appendix D, the table of the no-overlap checks and the controls after it |
| `leaflift-*.txt`, `primitive.txt` | Appendix D, the table of the leaves |
| `singular-*.txt` | Appendix D, "Boundaries between infinite supertiles"; `singular-control.txt` is the control that must fail |
| `fingerprint.txt`, `export.txt` | Appendix D, "What is and is not established" |
| `cocycle-frames.txt`, `returns.txt` | Section 4.1 (the worm's bounds are hat A's in a common frame); the lane theorem's statement for returns |

The Python checks and `t2check` were run on one export. Another export numbers the states of the
two automata differently; every count here stays the same except the three tallies of random
trials in `t1check-*.txt` (which trials are drawn depends on the numbering; every trial must be
rejected, and is).
