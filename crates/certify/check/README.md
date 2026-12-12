# Checks

Programs that check the certificates and what the certificates rest on. Each is separate from the
`certify` program, and most share no code with it. The paper referred to throughout is
"Certificates of Immortality for Gliders on the Hat and Spectre Tilings" (arXiv:2611.17569);
Appendix D is in the paper from version 2.

All commands are run from the repository root.

| Path | What it checks | In the paper |
|---|---|---|
| `check_certificate.py` | A certificate file, from the atlas and the record, in another language | Section 3.4, the independent checker |
| `transducer-crosscheck/` | The neighbour transducer against the recursive reference algorithm | Appendix C |
| `export/`, `t2check/`, `t1check/`, `trcheck/`, `gcheck/`, `leaflift/`, `singular/` | The neighbour recogniser, the transducer built from it, and the tiles the substitution places | Appendix D |
| `cocycle-frames/` | The cocycle bounds of the hat certificates in one frame, and displacements between visits to one situation | Section 3.3, the lane theorem; Section 4.1, the worm |

`recorded/` holds the output of every command of the last two rows, as run on this release. The
times below are from those runs, made several at once on a ten-core machine.

## The neighbour recogniser, the transducer and the placed tiles

Every program of this repository finds a tile's neighbours with a finite-state transducer from
S. Tatham's library `substitution-tiling-transducers` (version 0.1.0). The library builds the
transducer from a recogniser of pairs of addresses, and infers the recogniser from examples.
Appendix D of the paper proves what the certificates need from the two automata, and that the
tiles the library's substitution tables place do not overlap. Each proof ends in a finite
computation on the automata. These are the programs that carry the computations out.

### The export

```
cargo run --release --manifest-path crates/certify/check/export/Cargo.toml -- out/automata
```

writes, for the hat and for the spectre, what the library holds in memory:

| File | Contents |
|---|---|
| `NAME-recogniser.toml` | The neighbour recogniser R: a deterministic automaton over pairs of address symbols |
| `NAME-transducer.toml` | The neighbour transducer T that `certify` and the patch generator run |
| `NAME-geom.json` | The library's geometric description: tile outlines, edge vectors, edge deflations, seed adjacencies |
| `NAME-cs-coarse.toml`, `NAME-cs-fine.toml` | The combinatorial system before and after the library's refinement of tile types |
| `NAME-refinement.tsv` | The map from refined to unrefined tile types |

The symbols are strings such as `(edge 3 of hat)` and `(subtile 4 of F0)`. The library rebuilds
both automata in every process and numbers their states differently each time, so two exports
differ in the numbering and in nothing else. The counts in the tables of Appendix D do not depend
on the numbering: where a control redirects a transition "to the next state", the states are taken
in the order of a breadth-first search from the start state. The one exception in the programs'
output is the tally of `t1check`'s random trials, which the paper does not report.

### The programs

| Program | Checks | Proposition of Appendix D | Time |
|---|---|---|---|
| `t2check` (Rust) | (Tot), (Co), (C) on the recogniser, with the deletion control | The recognizers | seconds |
| `t1check/t1check.py` | Rebuilds the deflation diagrams in exact arithmetic, labels every recogniser state with a relative placement and verifies (S1) to (S4); compares placed patches with accepted pairs | The recognizers | seconds; with the options, 10 to 20 minutes for each tiling |
| `trcheck/trcheck.py` | Rebuilds the transducer from the recogniser and compares: (M), (A1), (A2), (L), (K) | The transducers | seconds |
| `gcheck/gcheck.py` | (Sym), (E), (V), (Cn), (P), and what the no-overlap theorem takes from the three programs above, repeated on the same files | The placed tiles do not overlap | under a second; with the options, 3 to 5 minutes for each tiling |
| `gcheck/review/corrupt.py` | The two constructed recognisers for which (G) is false, and other corruptions | Controls of the same | up to two minutes |
| `leaflift` (Rust), `leaflift/primitive.py` | Every leaf's ball of the atlas exploration against the ball rebuilt from accepted neighbours in a higher supertile; primitivity of the substitution | The paragraph "Leaves" and its table | 5 to 20 minutes for each radius |
| `singular` (Rust) | Every ball of a patch around a boundary between infinite supertiles, looked up among the leaves | The paragraph "Boundaries between infinite supertiles" | 3 to 20 minutes for each patch |

The Python programs need Python 3.11 or later, or an earlier Python 3 with the `tomli` package,
and `numpy` for `--overlap` only. The Python programs and `t2check` exit non-zero if a check
fails. `leaflift` and `singular` print counts; their READMEs say which must be zero.

```
cargo run --release --manifest-path crates/certify/check/t2check/Cargo.toml

python3 crates/certify/check/t1check/t1check.py out/automata hat --controls 200 --patch 5
python3 crates/certify/check/trcheck/trcheck.py out/automata hat --controls
python3 crates/certify/check/gcheck/gcheck.py out/automata hat --controls --patch 5 --overlap 5
python3 crates/certify/check/gcheck/review/corrupt.py out/automata hat
python3 crates/certify/check/leaflift/primitive.py out/automata

cargo run --release --manifest-path crates/certify/check/leaflift/Cargo.toml -- 9 hat 8 4
cargo run --release --manifest-path crates/certify/check/singular/Cargo.toml -- \
    check hat "(tile hat)(subtile 0 of F0):(subtile 5 of F0)" 64 9 10 11
```

and the same with `spectre` (`t2check` and `primitive.py` do both tilings in one run). The radii
and roots of the paper's runs are in `leaflift/README.md` and `singular/README.md`. The Rust
programs are stand-alone crates outside the workspace; each builds into a `target` folder of its
own. `t2check` also prints two counts under the letters (D) and (E), which no proof uses; its (E)
is not the (E) of the no-overlap proposition.

The numbers these programs print are the entries of the four tables of Appendix D.

### The fingerprint

Because the automata are rebuilt in every process, a check made on one export says something about
another process only if the two hold the same automaton. `trcheck.py` therefore prints a
fingerprint of the exported transducer: a 64-bit FNV-1a hash of a listing of its transitions in
which the states are renumbered breadth first from the start state, taking input symbols in the
order of their printed form. `certify` prints the same hash of the transducer it has built
whenever it builds an atlas, closes a certificate or checks an exploration graph, and on request:

```
cargo run --release -p certify -- fingerprint
```

With version 0.1.0 of the library the values are `2ceed549f1a3cb3c` for the hat and
`91dea84e21972591` for the spectre.

## The certificate checker and the transducer cross-check

`check_certificate.py` re-derives a certificate from the atlas and the record without using any of
`certify`'s code; the stratified Worms certificate takes `--strata 1:1`.

```
python3 crates/certify/check/check_certificate.py <certificate> <atlas> <record> [--index <i>]
```

`transducer-crosscheck` compares the transducer with the recursive reference algorithm (Appendix C
of the paper):

```
cd crates/certify/check/transducer-crosscheck && cargo run --release
```

## Cocycle bounds in a common frame

See `cocycle-frames/README.md`.
