//! Finite checks on the library's neighbour recogniser. Soundness (T1) together with (Tot), (Co)
//! and (C) below gives completeness (T2): Appendix D of the certificates paper, "Completeness from
//! soundness".
//!
//! The recogniser checked is `BuiltinSystem::recogniser_fine`, the pair DFA from which the library
//! builds the neighbour transducer in the same process.
//!
//! (Tot) every legal edge address is the first component of some path from the start state;
//! (Co)  every state reachable from the start state can reach an accepting state;
//! (C)   no transition leads from a non-accepting state to an accepting state on a pair of
//!       identical symbols.
//! Also reported, not used by the lemma: (D) accepting states only move to accepting states, on
//! identical pairs; (E) every transition into acceptance names one parent type and two different
//! subtiles. Control: deleting any single transition must make (Tot) fail.
use std::collections::{BTreeSet, HashMap, HashSet, VecDeque};

use substitution_tiling_transducers::address::EdgeAddrSymbol;
use substitution_tiling_transducers::combinatorial::{EdgeAddrDFA, RecogniserSymbol};
use tiling_core::{Tiling, TilingFamily};

type Trans = HashMap<usize, HashMap<RecogniserSymbol, usize>>;

/// (Tot), by the subset construction over first components in product with the DFA of legal edge
/// addresses. Returns (product states explored, stuck pairs, illegal symbols read): a stuck pair
/// is a reachable (set of recogniser states, legal next symbol) that no state of the set can read.
fn totality(trans: &Trans, start: usize, legal: &EdgeAddrDFA) -> (usize, u64, u64) {
    let mut seen: HashSet<(BTreeSet<usize>, _)> = HashSet::new();
    let mut queue = VecDeque::new();
    let s0 = (BTreeSet::from([start]), legal.start);
    seen.insert(s0.clone());
    queue.push_back(s0);
    let (mut stuck, mut illegal) = (0u64, 0u64);
    while let Some((set, ls)) = queue.pop_front() {
        let mut by_in: HashMap<EdgeAddrSymbol, BTreeSet<usize>> = HashMap::new();
        for s in &set {
            if let Some(m) = trans.get(s) {
                for (&RecogniserSymbol(a, _), &d) in m {
                    by_in.entry(a).or_default().insert(d);
                }
            }
        }
        let empty = HashMap::new();
        let lt = legal.trans.get(&ls).unwrap_or(&empty);
        for sym in by_in.keys() {
            if !lt.contains_key(sym) {
                illegal += 1;
            }
        }
        for (sym, &ld) in lt {
            match by_in.get(sym) {
                None => stuck += 1,
                Some(next) => {
                    let key = (next.clone(), ld);
                    if seen.insert(key.clone()) {
                        queue.push_back(key);
                    }
                }
            }
        }
    }
    (seen.len(), stuck, illegal)
}

fn main() {
    let mut all_ok = true;
    for (name, fam) in [("hat", TilingFamily::Hat), ("spectre", TilingFamily::Spectre)] {
        let tiling = Tiling::new(fam);
        let sys = tiling.system();
        let r = &sys.recogniser_fine;
        let legal = sys.cs_fine.edge_addr_dfa();
        let ntrans: usize = r.trans.values().map(|m| m.len()).sum();
        println!(
            "{name}: recogniser {} states ({} accepting), {} transitions; edge-address DFA {} states",
            r.all_states.len(),
            r.accept.len(),
            ntrans,
            legal.all_states.len()
        );

        let (explored, stuck, illegal) = totality(&r.trans, r.start, &legal);
        println!("  (Tot) product states explored {explored}; stuck pairs {stuck}; illegal symbols read {illegal}");

        let mut reach: HashSet<usize> = HashSet::from([r.start]);
        let mut q = VecDeque::from([r.start]);
        let mut rev: HashMap<usize, Vec<usize>> = HashMap::new();
        for (&s, m) in &r.trans {
            for &d in m.values() {
                rev.entry(d).or_default().push(s);
            }
        }
        while let Some(s) = q.pop_front() {
            if let Some(m) = r.trans.get(&s) {
                for &d in m.values() {
                    if reach.insert(d) {
                        q.push_back(d);
                    }
                }
            }
        }
        let mut co: HashSet<usize> = r.accept.clone();
        let mut q: VecDeque<usize> = r.accept.iter().copied().collect();
        while let Some(s) = q.pop_front() {
            for &p in rev.get(&s).map(|v| v.as_slice()).unwrap_or(&[]) {
                if co.insert(p) {
                    q.push_back(p);
                }
            }
        }
        let unreachable = r.all_states.iter().filter(|s| !reach.contains(s)).count();
        let dead = reach.iter().filter(|s| !co.contains(s)).count();
        println!("  (Co)  states unreachable from start {unreachable}; reachable states that cannot reach acceptance {dead}");

        let (mut entering, mut c_bad, mut d_bad, mut e_bad) = (0, 0, 0, 0);
        for (&s, m) in &r.trans {
            for (&RecogniserSymbol(a, b), &d) in m {
                let (sa, da) = (r.accept.contains(&s), r.accept.contains(&d));
                if !sa && da {
                    entering += 1;
                    if a == b {
                        c_bad += 1;
                    }
                    match (a, b) {
                        (
                            EdgeAddrSymbol::Supertile { parent_type: p1, subtile: i1 },
                            EdgeAddrSymbol::Supertile { parent_type: p2, subtile: i2 },
                        ) if p1 == p2 && i1 != i2 => {}
                        _ => e_bad += 1,
                    }
                }
                if sa && (!da || a != b) {
                    d_bad += 1;
                }
            }
        }
        println!("  (C)   transitions into acceptance {entering}; of which on an identical pair {c_bad}");
        println!("  (D)   transitions out of accepting states that leave acceptance or change the pair {d_bad}");
        println!("  (E)   transitions into acceptance not of the form (one parent type, two subtiles) {e_bad}");

        let (mut total, mut caught) = (0, 0);
        let all: Vec<(usize, RecogniserSymbol)> =
            r.trans.iter().flat_map(|(&s, m)| m.keys().map(move |&k| (s, k))).collect();
        for (s, k) in all {
            let mut t: Trans = r.trans.clone();
            t.get_mut(&s).unwrap().remove(&k);
            total += 1;
            if totality(&t, r.start, &legal).1 > 0 {
                caught += 1;
            }
        }
        println!("  control: single-transition deletions that make (Tot) fail: {caught} of {total}");

        let ok = stuck == 0 && illegal == 0 && dead == 0 && c_bad == 0;
        println!("  hypotheses (Tot), (Co), (C) of the lemma: {}", if ok { "HOLD" } else { "FAIL" });
        all_ok &= ok;
    }
    if !all_ok {
        std::process::exit(1);
    }
}
