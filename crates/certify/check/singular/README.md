# singular: patches around a boundary between infinite supertiles

Appendix D of the certificates paper, the paragraph "Boundaries between infinite supertiles". Some
tilings of the hull are unions of several infinite supertiles, and across the boundary between two
of them no run of the transducer ever accepts. This program builds a patch around a root whose
repeating address is not eventually interior, so that the patch holds such a boundary, checks that
the patch is a geometrically valid piece of tiling, and tests whether the R-ball of every cell at
least R+1 from the rim is the ball of some leaf of the atlas exploration (replayed in the same
process; no atlas file is read). Balls are compared in the canonical form of `../leaflift` (type,
class, neighbour, back edge).

The patch is built by breadth-first search keyed by exact placement, using the library's
neighbour routine for eventually periodic addresses. The repository's own patch generator keys
cells by address and `certify validate` refuses roots with a never-accepting edge, so neither could
be used. `SINGULAR_KEY=addr` switches to keying by address, as a control.

From the repository root:

```
cargo run --release --manifest-path crates/certify/check/singular/Cargo.toml -- cycles hat
cargo run --release --manifest-path crates/certify/check/singular/Cargo.toml -- \
    check hat "(tile hat)(subtile 0 of F0):(subtile 5 of F0)" 64 9 10 11
```

`cycles` lists the repeating cycles of length 1 and 2 and whether each is interior. `check` takes
the root, the patch radius and one or more ball radii. The paper's four patches:

```
check hat "(tile hat)(subtile 0 of F0):(subtile 5 of F0)" 64 9 10 11
check hat "(tile hat)(subtile 0 of F1):(subtile 5 of F1)" 64 9
check spectre "(tile spectre)(subtile 0 of Psi):(subtile 7 of Psi)" 64 9 10 11
check spectre "(tile spectre)(subtile 0 of Xi):(subtile 7 of Pi)(subtile 7 of Xi)" 64 9
```

These take 3 to 20 minutes each, the two with three ball radii the longest; patch radius 24 with
R = 2, 3 takes seconds. A failure is a cell
printed as MISSING, or a non-zero count in the geometry line.

The control, keyed by address on the cone root, must fail:

```
SINGULAR_KEY=addr crates/certify/check/singular/target/release/singular \
    check hat "(tile hat):(subtile 0 of F0)" 24 2 3
```
