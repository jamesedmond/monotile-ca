# trcheck: the transducer against the recogniser it is built from

Appendix D of the certificates paper, "From the recognizer to the transducer". The properties
proved for the recogniser pass to the transducer if the transducer is the machine the construction
gives and the sets of that construction have a certain form. This program rebuilds the machine and
checks both.

From the repository root, after the export (see `../README.md`):

```
python3 crates/certify/check/trcheck/trcheck.py out/automata hat --controls
python3 crates/certify/check/trcheck/trcheck.py out/automata spectre --controls
```

It needs Python 3.11 or later, or an earlier Python 3 with the `tomli` package, and exits non-zero
if any check fails. Symbols are compared as strings; nothing is numerical. A run with controls
takes a few seconds.

The program rebuilds a transducer from the exported recogniser by its own implementation of the
construction (Tatham's Algorithm 6), keeping the sets of pairs (recogniser state, pending output)
that the library discards, and checks

- (M) the rebuilt machine is the library's transducer up to the numbering of states;
- (A1) no set mixes accepting and non-accepting recogniser states;
- (A2) every set containing an accepting recogniser state is one possibility with nothing pending;
- (L) no pending string is longer than two symbols, and the lag computed on the transducer alone
  (symbols read less symbols written) agrees with it state by state: (T3);
- (K) accepting transducer states copy their input and stay accepting: (T4);
- (R) accepting recogniser states move only on identical pairs, to accepting states.

The controls delete each recogniser transition, redirect each one to the next state, redirect each
transducer transition in the same way, change each output string (its last symbol removed,
or the input symbol inserted where it is empty) and change each accepting flag. Every change must
be detected by (M). "The next state" is taken in the order of a breadth-first search from the start
state, the transitions of a state in the order of the printed form of their symbols, so that the
controls are the same for every export.

The program also prints the fingerprint of the exported transducer (see `../README.md`).
