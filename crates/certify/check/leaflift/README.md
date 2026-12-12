# leaflift: leaves of the exploration against balls rebuilt in a higher supertile

Appendix D of the certificates paper, the paragraph "Leaves". At a leaf of the atlas exploration
most adjacencies inside the ball were named from output the transducer wrote before it accepted.
For every leaf this program

1. replays the exploration of `certify::atlas::explore` through the crate's public interface and
   counts the leaves holding an adjacency inside the ball whose run has not accepted;
2. extends the centre's address until every edge of every tile within the radius is accepted;
3. rebuilds the ball there from accepted neighbours only (full addresses and the transducer's
   transition table, none of the exploration's bookkeeping);
4. compares it, tile by tile and edge by edge (type, class, neighbour and back edge), with the
   ball the leaf holds.

From the repository root:

```
cargo run --release --manifest-path crates/certify/check/leaflift/Cargo.toml -- R (hat|spectre) [CAP] [BEAM]
```

`CAP` (default 4) is the largest number of extra levels tried. `BEAM` (default 0) is 0 to try
every extension of each length, stopping at the first length at which one works and comparing
every one that works at that length; otherwise only the `BEAM` extensions that got furthest
before an unaccepted edge are extended. The paper's runs are `R hat 8 4` and `R spectre 8 4` for
R = 9, 10, 11 (5 to 20 minutes each); `2 hat 4 0` and `3 hat 6 4` take seconds.

A failure is a non-zero count after "differing from the leaf's ball", "no lift within" or
"anomalies in leaf structure". "distinct balls among the leaves" should equal the atlas's number
of balls for that centre type.

## primitive.py

```
python3 crates/certify/check/leaflift/primitive.py out/automata
```

Checks that the metatile substitution is primitive on the library's refined types, from the fine
combinatorial system written by the export. The converse half of the lemma "every legal ball is a
leaf" (Section 3.1 of the paper) uses it. Expected: hat, third power positive; spectre, second; no
type is never a child. Exits non-zero otherwise.
