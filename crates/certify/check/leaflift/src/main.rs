//! For every leaf of the atlas exploration at radius R: extend the centre's address to a higher
//! supertile in which every edge of every tile of the ball is ACCEPTED by the transducer, rebuild
//! the ball there from accepted neighbours only (full addresses, no partial output, none of the
//! atlas's incremental machinery), and compare with the ball the leaf recorded.
//!
//! usage: leaflift R (hat|spectre) [CAP] [BEAM]      (see README.md; CAP: most extra levels tried,
//! default 4; BEAM: 0 tries every extension, otherwise the number of extensions kept at each length)
use std::collections::{HashMap, HashSet, VecDeque};

use certify::atlas::{Config, Region, Slot};
use certify::ctx::Ctx;
use substitution_tiling_transducers::address::EdgeAddrSymbol;
use substitution_tiling_transducers::common::TileIndex;
use tiling_core::{Tiling, TilingFamily};

type Step = (TileIndex, usize);
/// One tile of a canonical ball: type, class, and per edge the (ball index, back edge) of the
/// neighbour, or None if the neighbour is not within the radius.
type CanonTile = (TileIndex, u16, Vec<Option<(u32, u8)>>);

/// Run the transducer over the full address of (ty, path) across `edge`. Some((neighbour type,
/// back edge, neighbour path)) if it ends in an accepting state, None otherwise.
fn neighbour(ctx: &Ctx, ty: TileIndex, path: &[Step], edge: usize) -> Option<(TileIndex, u8, Vec<Step>)> {
    let tr = ctx.tr;
    let mut state = tr.start;
    let mut out: Vec<EdgeAddrSymbol> = Vec::with_capacity(path.len() + 1);
    let mut feed = |state: &mut usize, sym: EdgeAddrSymbol| {
        let (next, o) = tr.trans[state].get(&sym).expect("illegal symbol");
        *state = *next;
        out.extend(o.iter().cloned());
    };
    feed(&mut state, EdgeAddrSymbol::Initial { base_type: ty, edge });
    for &(p, s) in path {
        feed(&mut state, EdgeAddrSymbol::Supertile { parent_type: p, subtile: s });
    }
    if !tr.accept.contains(&state) {
        return None;
    }
    assert_eq!(out.len(), path.len() + 1, "accepted with output pending");
    let EdgeAddrSymbol::Initial { base_type, edge: back } = out[0] else { panic!("first output is not an edge symbol") };
    let npath = out[1..]
        .iter()
        .map(|s| match s {
            EdgeAddrSymbol::Supertile { parent_type, subtile } => (*parent_type, *subtile),
            _ => panic!("later output is not a supertile symbol"),
        })
        .collect();
    Some((base_type, back as u8, npath))
}

/// The ball of radius r around (ty, path) from accepted neighbours only. Err(number of tiles fully
/// expanded) if some edge of some tile within r is not accepted at this address length.
fn lifted_ball(ctx: &Ctx, ty: TileIndex, path: &[Step], r: u32, nedges: usize) -> Result<Vec<CanonTile>, usize> {
    let mut tiles: Vec<(TileIndex, Vec<Step>, u32)> = vec![(ty, path.to_vec(), 0)];
    let mut index: HashMap<(TileIndex, Vec<Step>), u32> = HashMap::from([((ty, path.to_vec()), 0)]);
    let mut links: Vec<Vec<(u32, u8)>> = Vec::new();
    let mut i = 0;
    while i < tiles.len() && tiles[i].2 <= r {
        let (t, p, d) = tiles[i].clone();
        let mut row = Vec::with_capacity(nedges);
        for e in 0..nedges {
            let Some((nt, back, np)) = neighbour(ctx, t, &p, e) else { return Err(i) };
            let next = tiles.len() as u32;
            let j = *index.entry((nt, np.clone())).or_insert(next);
            if j == next {
                tiles.push((nt, np, d + 1));
            }
            row.push((j, back));
        }
        links.push(row);
        i += 1;
    }
    Ok(
        links
            .iter()
            .enumerate()
            .map(|(i, row)| {
                let (t, p, _) = &tiles[i];
                let class = ctx.class_of[&p[0]];
                (*t, class, row.iter().map(|&(j, b)| (tiles[j as usize].2 <= r).then_some((j, b))).collect())
            })
            .collect(),
    )
}

/// The leaf's own ball in the same canonical form, by breadth-first search over its resolved slots.
/// Also returns (in-ball adjacencies whose run has not accepted, anomalies).
fn leaf_ball(cfg: &Config, r: u32) -> (Vec<CanonTile>, u64, u64) {
    let mut order: Vec<(u32, u32)> = vec![(0, 0)]; // (cfg tile id, depth)
    let mut index: HashMap<u32, u32> = HashMap::from([(0, 0)]);
    let mut links: Vec<Vec<Option<(u32, u8)>>> = Vec::new();
    let (mut live, mut anomalies) = (0u64, 0u64);
    let mut i = 0;
    while i < order.len() && order[i].1 <= r {
        let (id, d) = order[i];
        let t = &cfg.tiles[id as usize];
        if t.dist != d {
            anomalies += 1;
        }
        let mut row = Vec::with_capacity(t.slots.len());
        for s in &t.slots {
            match s {
                Slot::Resolved { target, back, .. } => {
                    let next = order.len() as u32;
                    let j = *index.entry(*target).or_insert(next);
                    if j == next {
                        order.push((*target, d + 1));
                    }
                    row.push(Some((j, *back)));
                }
                _ => {
                    // pending, or dropped as outside the region: not expected next to a ball tile
                    anomalies += 1;
                    row.push(None);
                }
            }
        }
        links.push(row);
        i += 1;
    }
    let in_ball = |j: u32| order[j as usize].1 <= r;
    for (i, row) in links.iter().enumerate() {
        let t = &cfg.tiles[order[i].0 as usize];
        for (e, l) in row.iter().enumerate() {
            if let (Some((j, _)), Slot::Resolved { run: Some(_), .. }) = (l, &t.slots[e]) {
                if in_ball(*j) {
                    live += 1;
                }
            }
        }
    }
    let canon = links
        .iter()
        .enumerate()
        .map(|(i, row)| {
            let t = &cfg.tiles[order[i].0 as usize];
            (t.ty, t.class, row.iter().map(|l| l.filter(|&(j, _)| in_ball(j))).collect())
        })
        .collect();
    (canon, live, anomalies)
}

fn show(ctx: &Ctx, ty: TileIndex, path: &[Step]) -> String {
    let mut s = ctx.tile_name(ty).to_string();
    for &(p, k) in path {
        s += &format!(" < {} of {}", k, ctx.tile_name(p));
    }
    s
}

fn main() {
    let r: u32 = std::env::args().nth(1).unwrap().parse().unwrap();
    let which = std::env::args().nth(2).unwrap();
    let cap: usize = std::env::args().nth(3).map_or(4, |s| s.parse().unwrap());
    // beam width: 0 = try every extension of each length (small radii); otherwise keep only the
    // `beam` extensions that got furthest before an unaccepted edge, and extend those
    let beam: usize = std::env::args().nth(4).map_or(0, |s| s.parse().unwrap());
    let fam = if which == "hat" { TilingFamily::Hat } else { TilingFamily::Spectre };
    let tiling = Tiling::new(fam);
    let ctx = Ctx::new(&tiling);
    for &ty in &ctx.base_types {
        let root_placement = ctx.od.place_default(ty);
        let region = Region { centre: ctx.centroid(&root_placement), radius: (f64::from(r) + 1.0) * ctx.d_nb, d_tile: ctx.d_tile, end: None };
        let root = Config::root(&ctx, ty, &region, false);
        let mut seen: HashSet<Vec<u8>> = HashSet::from([root.key(&ctx)]);
        let mut stack = vec![root];
        let (mut nodes, mut leaves, mut leaves_live, mut anomalies) = (0u64, 0u64, 0u64, 0u64);
        let (mut lifted, mut lifts_compared, mut mismatches, mut no_lift, mut mismatch_leaves) = (0u64, 0u64, 0u64, 0u64, 0u64);
        let mut extra: HashMap<usize, u64> = HashMap::new();
        let mut example_done = false;
        let mut forms: HashSet<Vec<CanonTile>> = HashSet::new();
        while let Some(cfg) = stack.pop() {
            nodes += 1;
            if !cfg.is_leaf(r) {
                for &(p, s) in ctx.legal_parents(cfg.layer, cfg.top) {
                    let mut child = cfg.clone();
                    child.feed(&ctx, &region, (p, s));
                    if seen.insert(child.key(&ctx)) {
                        stack.push(child);
                    }
                }
                continue;
            }
            leaves += 1;
            let (canon, live, anom) = leaf_ball(&cfg, r);
            anomalies += anom;
            if live > 0 {
                leaves_live += 1;
            }
            forms.insert(canon.clone());
            let nedges = cfg.tiles[0].slots.len();
            // extensions by increasing length, breadth first; stop at the first length with a lift
            let mut frontier: VecDeque<Vec<Step>> = VecDeque::from([cfg.path.clone()]);
            let mut found = false;
            let mut bad = false;
            for k in 0..=cap {
                let mut failed: Vec<(usize, &Vec<Step>)> = Vec::new();
                for path in &frontier {
                    match lifted_ball(&ctx, ty, path, r, nedges) {
                        Ok(ball) => {
                            found = true;
                            lifts_compared += 1;
                            if ball != canon {
                                mismatches += 1;
                                bad = true;
                            }
                            if live > 0 && !example_done {
                                example_done = true;
                                println!("  example: leaf at {} ({} tiles in the ball, {} in-ball adjacencies not accepted); every edge accepted {} level(s) higher at {}; balls {}",
                                    show(&ctx, ty, &cfg.path), canon.len(), live, k, show(&ctx, ty, path), if ball == canon { "equal" } else { "DIFFER" });
                            }
                        }
                        Err(progress) => failed.push((progress, path)),
                    }
                }
                if found {
                    *extra.entry(k).or_default() += 1;
                    break;
                }
                if beam > 0 {
                    failed.sort_by(|a, b| b.0.cmp(&a.0));
                    failed.truncate(beam);
                }
                let mut next = VecDeque::new();
                if k < cap {
                    for (_, path) in &failed {
                        let top = path.last().unwrap().0;
                        for &(p, s) in ctx.legal_parents(cfg.layer, top) {
                            let mut longer = (*path).clone();
                            longer.push((p, s));
                            next.push_back(longer);
                        }
                    }
                }
                frontier = next;
            }
            if found { lifted += 1 } else { no_lift += 1 }
            if bad { mismatch_leaves += 1 }
        }
        let mut dist: Vec<(usize, u64)> = extra.into_iter().collect();
        dist.sort();
        println!("{which} centre {} R={r}: nodes {nodes}; leaves {leaves}; with an unaccepted in-ball adjacency {leaves_live}; lifted to a supertile with every edge accepted {lifted} (no lift within {cap} levels: {no_lift}); extra levels needed {dist:?}; lifted balls compared {lifts_compared}; differing from the leaf's ball {mismatches} (on {mismatch_leaves} leaves); anomalies in leaf structure {anomalies}; distinct balls among the leaves {}",
            ctx.tile_name(ty), forms.len());
    }
}
