# Cocycle bounds in a common frame

`certify cocycle` bounds the mean displacement of every cycle along and across a reference cycle,
the first cycle its search reaches. For Trevorrow's worm that is A+B (42 generations, 89.867
units); for the other eight hat certificates it is A (26 generations, 55.749 units). The printed
bounds of the worm are therefore taken in a frame 0.1189 degrees from the others', and differ from
them in the sixth digit (cycle means 2.139680 to 2.144205 against 2.139676 to 2.144209; heading
interval 0.1192 degrees wide against 0.1189).

`cocycle_frames.py` recomputes the four extremes of each certificate along A and again along A+B,
exactly (weights in Z + Z sqrt 3, Karp's algorithm, no floating point in any comparison), and
compares them between certificates. It shares no code with `certify`; it reads only the
certificate files. From the repository root:

```
python3 crates/certify/check/cocycle-frames/cocycle_frames.py     # the nine hat files, a few seconds
```

**Claim and kill condition, stated before the first run:** the worm's bounds are hat A's when both
are taken along the same reference vector; killed if any of the four extremes along A, or any of
the four along A+B, differs between the two certificates.

**Result:** all nine hat certificates (hat A, hat B, the captured object, the three files of hat C,
the worm, the wake traveller, the spectre rule on the hat) have exactly the same four extremes
along A, and exactly the same four along A+B. Along A the program reproduces `certify`'s printed
bounds for hat A; along A+B it reproduces those printed for the worm. So the two sets of printed
numbers are the same bounds in two frames.

The program also recovers every stored offset as an element of Z[zeta_12] by a search over
|b| <= 2000 and requires exactly one candidate within 1e-6: each of the nine files has between 8
and 32 distinct offsets, with coefficients of at most 20.

## Displacements between visits to one situation

`returns.py` follows a certificate's seeding flight (the `observed` list of a closure file) and
tests every displacement between two visits to the same situation against the extremes that
`certify cocycle --exact` prints for that file, and, for the hat files, against the cone spanned by
A+B and A in exact arithmetic. It runs `target/release/certify`, so build the workspace first.

```
python3 crates/certify/check/cocycle-frames/returns.py [names or paths of closure files]
```

**Claim and kill condition, stated before the run:** between two visits to the same situation, n
generations apart, the mean displacement per generation has its along and across components within
the printed extremes, so the object has advanced at least n times the speed bound and the heading
of its displacement is in the interval; killed by one pair outside.

**Result:** twelve flights (the seven certified objects, with both members of each pair, and the
three objects from outside the census), 14,019 pairs of visits to one situation, none outside.
Both ends of the interval and the lower speed bound are attained (returns of 26 and 42 generations
are single cycles A and A+B). Between different situations at least 26 generations apart, 89% to
94% of displacements have a component outside: the centre tile lies within 6 to 18 units across
the fitted line of the path, and the interval allows 2.6 units at 1,250 units' length. From first
to last generation six of the twelve flights have a net heading outside the interval (the worm's
by 0.22 degrees).

### The twelve flights

Four committed certificate files carry their seeding flight: hat A, the worm, the wake traveller
and the spectre rule on the hat. The others do not, and the second spectre object's file was closed
from the census's situations. For these the closure is run again with the arguments the file's
`entry` records, which gives the same situations, transitions and motions together with the
flight. The atlases are those of the paper's Reproduction appendix (`certify atlas hat 9 --verify
--out out/atlas-hat-r9.json`, and likewise hat 10 and 11, spectre 9 and 11).

```
C=target/release/certify; O=out/returns; mkdir -p $O
$C closure results/hat-tableevolve-r48-s22.jsonl out/atlas-hat-r10.json --radius 384 --start 60 --k 4 --out $O/hat-B.json
$C closure results/hat-lanechange.jsonl out/atlas-hat-r9.json --radius 384 --start 250 --k 4 --out $O/hat-A-capture.json
for c in 0 1 2; do
  $C closure results/hat-tableevolve-r48-s23.jsonl out/atlas-hat-r11.json --radius 384 --start 200 --k 4 --component $c --out $O/hat-C-$c.json
done
for c in 0 1; do
  $C closure results/spectre-tableevolve-r48-s33.jsonl out/atlas-spectre-r9.json --radius 384 --start 60 --k 4 --component $c --out $O/spectre-$c.json
done
$C closure results/certificates/census-objects.jsonl out/atlas-spectre-r11.json --radius 256 --start 60 --k 4 --index 23 --out $O/spectre-second.json

python3 crates/certify/check/cocycle-frames/returns.py hat-A-s21-k4-R9 $O/hat-B.json $O/hat-A-capture.json \
    $O/hat-C-0.json $O/hat-C-1.json $O/hat-C-2.json $O/spectre-0.json $O/spectre-1.json $O/spectre-second.json \
    hat-worms-trevorrow-k4-R9 hat-wake-gabbay-k4-R9 hat-s33-k4-R9
```
