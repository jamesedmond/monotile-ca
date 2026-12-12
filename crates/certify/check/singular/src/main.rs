//! Patches of tilings that contain an infinite-order supertile boundary, against the atlas.
//!
//! usage: singular cycles (hat|spectre)
//!        singular check (hat|spectre) ROOT PATCH_RADIUS R [R ...]
//!
//! `check` builds the patch by breadth-first search keyed by EXACT PLACEMENT, not by address (the
//! project's generator keys by address, which folds a tiling whose infinite supertiles share an
//! address), checks that the patch is a geometrically valid piece of tiling, and tests whether the
//! R-ball of every cell deep inside it is the ball of some leaf of the atlas exploration.
use std::collections::{HashMap, HashSet, VecDeque};

use certify::atlas::{Config, Region, Slot};
use certify::ctx::Ctx;
use substitution_tiling_transducers::address::{EPTileAddress, TileAddrSymbol, TileAddress};
use substitution_tiling_transducers::common::{DisplayViaSystem, System, TileIndex};
use substitution_tiling_transducers::geometric::TilePlacement;
use tiling_core::{Tiling, TilingFamily};

type CanonTile = (TileIndex, u16, Vec<Option<(u32, u8)>>);

/// The leaf's ball in canonical form (as ../leaflift).
fn leaf_ball(cfg: &Config, r: u32) -> Vec<CanonTile> {
    let mut order: Vec<(u32, u32)> = vec![(0, 0)];
    let mut index: HashMap<u32, u32> = HashMap::from([(0, 0)]);
    let mut links: Vec<Vec<Option<(u32, u8)>>> = Vec::new();
    let mut i = 0;
    while i < order.len() && order[i].1 <= r {
        let (id, d) = order[i];
        let t = &cfg.tiles[id as usize];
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
                _ => panic!("pending or dropped slot next to a ball tile"),
            }
        }
        links.push(row);
        i += 1;
    }
    links
        .iter()
        .enumerate()
        .map(|(i, row)| {
            let t = &cfg.tiles[order[i].0 as usize];
            (t.ty, t.class, row.iter().map(|l| l.filter(|&(j, _)| order[j as usize].1 <= r)).collect())
        })
        .collect()
}

/// Every leaf ball of the atlas exploration at radius r, all centre types.
fn atlas_forms(ctx: &Ctx, r: u32) -> HashSet<Vec<CanonTile>> {
    let mut forms = HashSet::new();
    for &ty in &ctx.base_types {
        let root_placement = ctx.od.place_default(ty);
        let region = Region { centre: ctx.centroid(&root_placement), radius: (f64::from(r) + 1.0) * ctx.d_nb, d_tile: ctx.d_tile, end: None };
        let root = Config::root(ctx, ty, &region, false);
        let mut seen: HashSet<Vec<u8>> = HashSet::from([root.key(ctx)]);
        let mut stack = vec![root];
        while let Some(cfg) = stack.pop() {
            if cfg.is_leaf(r) {
                forms.insert(leaf_ball(&cfg, r));
                continue;
            }
            for &(p, s) in ctx.legal_parents(cfg.layer, cfg.top) {
                let mut child = cfg.clone();
                child.feed(ctx, &region, (p, s));
                if seen.insert(child.key(ctx)) {
                    stack.push(child);
                }
            }
        }
    }
    forms
}

struct Cell {
    addr: EPTileAddress,
    place: TilePlacement,
    dist: u32,
    class: u16,
    ty: TileIndex,
    /// per edge: (neighbour cell, back edge, accepted at a finite level); empty if not expanded
    adj: Vec<(u32, u8, bool)>,
}

fn cross(a: [f64; 2], b: [f64; 2]) -> f64 { a[0] * b[1] - a[1] * b[0] }
fn sub(a: [f64; 2], b: [f64; 2]) -> [f64; 2] { [a[0] - b[0], a[1] - b[1]] }

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let fam = if args[2] == "hat" { TilingFamily::Hat } else { TilingFamily::Spectre };
    let tiling = Tiling::new(fam);
    let ctx = Ctx::new(&tiling);
    let cs = ctx.cs;
    if args[1] == "cycles" {
        // the self-parent layer
        let mut layer = cs.lookup_layer(cs.base_layer);
        while layer.parent != layer.index { layer = cs.lookup_layer(layer.parent); }
        let mut tiles: Vec<TileIndex> = layer.tiles.clone();
        tiles.sort();
        for &t in &tiles {
            for (s, &c) in layer.subtiles[&t].iter().enumerate() {
                if c == t {
                    println!("1-cycle  {} = subtile {s} of {}: interior {}", cs.lookup_tile_name(t), cs.lookup_tile_name(t), tiling.cycle_is_interior(&[(t, s)]));
                }
            }
        }
        for &t in &tiles {
            for &u in &tiles {
                if u <= t { continue; }
                for (s, &c) in layer.subtiles[&u].iter().enumerate() {
                    if c != t { continue; }
                    for (s2, &c2) in layer.subtiles[&t].iter().enumerate() {
                        if c2 != u { continue; }
                        // t = subtile s of u, u = subtile s2 of t
                        println!("2-cycle  {} = subtile {s} of {}, {} = subtile {s2} of {}: interior {}",
                            cs.lookup_tile_name(t), cs.lookup_tile_name(u), cs.lookup_tile_name(u), cs.lookup_tile_name(t), tiling.cycle_is_interior(&[(u, s), (t, s2)]));
                    }
                }
            }
        }
        let base = cs.lookup_layer(cs.base_layer);
        let meta = cs.lookup_layer(base.parent);
        for &t in &tiles {
            if let Some(subs) = meta.subtiles.get(&t) { let _ = subs; }
        }
        for (t, subs) in &base.subtiles {
            let names: Vec<&str> = subs.iter().map(|s| cs.lookup_tile_name(*s)).collect();
            println!("base tiles of {}: {names:?}", cs.lookup_tile_name(*t));
        }
        return;
    }
    let root = &args[3];
    let radius: u32 = args[4].parse().unwrap();
    let rs: Vec<u32> = args[5..].iter().map(|s| s.parse().unwrap()).collect();
    let tr = &ctx.sys.tr;
    let od = &ctx.od;
    let root_addr = EPTileAddress::parse(root, &ctx.sys.tmap).expect("bad root address");
    let class_of = |addr: &EPTileAddress| -> u16 {
        let TileAddrSymbol::Supertile { parent_type, subtile } = addr.get(1).unwrap() else { panic!("symbol 1") };
        ctx.class_of[&(parent_type, subtile)]
    };

    // 1. the patch, keyed by placement
    let ty0 = root_addr.base_type().unwrap();
    let p0 = od.place_default(ty0);
    let mut by_place: HashMap<TilePlacement, u32> = HashMap::from([(p0.clone(), 0)]);
    let mut cells = vec![Cell { class: class_of(&root_addr), addr: root_addr, place: p0, dist: 0, ty: ty0, adj: Vec::new() }];
    let by_addr_mode = std::env::var("SINGULAR_KEY").is_ok_and(|v| v == "addr");
    let mut by_addr: HashMap<EPTileAddress, u32> = HashMap::from([(cells[0].addr.clone(), 0)]);
    let mut queue: VecDeque<u32> = VecDeque::from([0]);
    let (mut addr_conflicts, mut self_adjacent_addr, mut unaccepted_edges) = (0u64, 0u64, 0u64);
    while let Some(a) = queue.pop_front() {
        let (addr, place, dist, ty) = { let c = &cells[a as usize]; (c.addr.clone(), c.place.clone(), c.dist, c.ty) };
        if dist >= radius { continue; }
        let mut adj = Vec::new();
        for e in 0..cs.lookup_tile_nedges(ty) {
            let (naddr, back, accept) = addr.neighbour_with_accept_point(e, tr).unwrap();
            if accept.is_none() { unaccepted_edges += 1; }
            if naddr == addr { self_adjacent_addr += 1; }
            let nty = naddr.base_type().unwrap();
            let nplace = od.place_next_to_tile(nty, back, &place, e);
            let next = cells.len() as u32;
            // control: SINGULAR_KEY=addr identifies cells by address, as the project's generator does
            let b = if by_addr_mode {
                *by_addr.entry(naddr.clone()).or_insert(next)
            } else {
                *by_place.entry(nplace.clone()).or_insert(next)
            };
            if b == next {
                cells.push(Cell { class: class_of(&naddr), addr: naddr, place: nplace, dist: dist + 1, ty: nty, adj: Vec::new() });
                queue.push_back(b);
            } else if cells[b as usize].addr != naddr {
                addr_conflicts += 1;
            }
            adj.push((b, back as u8, accept.is_some()));
        }
        cells[a as usize].adj = adj;
    }
    let distinct_addrs: HashSet<&EPTileAddress> = cells.iter().map(|c| &c.addr).collect();
    let boundary_cells = cells.iter().filter(|c| c.adj.iter().any(|x| !x.2)).count();
    println!("root {}", cells[0].addr.display(cs));
    {
        // which infinite supertiles meet in the patch: cells by repeating part of the address
        let mut tails: HashMap<String, usize> = HashMap::new();
        for c in &cells {
            let t: Vec<String> = c.addr.repeating.iter().map(|s| match s {
                TileAddrSymbol::Supertile { parent_type, subtile } => format!("{subtile} of {}", cs.lookup_tile_name(*parent_type)),
                _ => String::from("?"),
            }).collect();
            *tails.entry(t.join(" < ")).or_default() += 1;
        }
        let mut tails: Vec<(String, usize)> = tails.into_iter().collect();
        tails.sort();
        println!("cells by repeating part of the address: {tails:?}");
    }
    println!("patch radius {radius}: {} cells, {} distinct addresses; directed edges whose run never accepts {unaccepted_edges} (on {boundary_cells} cells); edges leading to a tile with the cell's own address {self_adjacent_addr}; one placement reached with two addresses {addr_conflicts}",
        cells.len(), distinct_addrs.len());

    // 2. geometric validity
    let verts: Vec<Vec<(String, [f64; 2])>> = cells.iter().map(|c| od.tile_vertices(&c.place).map(|v| (format!("{v}"), v.to_float().expect("float"))).collect()).collect();
    let mut directed: HashMap<(&str, &str), u32> = HashMap::new();
    let mut angle: HashMap<&str, f64> = HashMap::new();
    let mut clockwise = 0u64;
    for v in &verts {
        let n = v.len();
        let area2: f64 = (0..n).map(|i| cross(v[i].1, v[(i + 1) % n].1)).sum();
        if area2 < 0.0 { clockwise += 1; }
        for i in 0..n {
            *directed.entry((&v[i].0, &v[(i + 1) % n].0)).or_default() += 1;
            let prev = sub(v[(i + n - 1) % n].1, v[i].1);
            let next = sub(v[(i + 1) % n].1, v[i].1);
            let mut ang = cross(next, prev).atan2(next[0] * prev[0] + next[1] * prev[1]);
            if ang < 0.0 { ang += std::f64::consts::TAU; }
            if area2 < 0.0 { ang = std::f64::consts::TAU - ang; }
            *angle.entry(&v[i].0).or_default() += ang;
        }
    }
    let dup_directed = directed.values().filter(|&&k| k > 1).count();
    // adjacency really is edge to edge
    let mut bad_glue = 0u64;
    for (a, c) in cells.iter().enumerate() {
        for (e, &(b, back, _)) in c.adj.iter().enumerate() {
            let (va, vb) = (&verts[a], &verts[b as usize]);
            let (na, nb) = (va.len(), vb.len());
            if va[e].0 != vb[(back as usize + 1) % nb].0 || va[(e + 1) % na].0 != vb[back as usize].0 { bad_glue += 1; }
        }
    }
    // interior vertices: corners sum to a full turn
    let margin = 3;
    let mut interior: HashSet<&str> = HashSet::new();
    for (a, c) in cells.iter().enumerate() {
        if c.dist + margin <= radius { for v in &verts[a] { interior.insert(&v.0); } }
    }
    let bad_angle = interior.iter().filter(|k| (angle[*k] - std::f64::consts::TAU).abs() > 1e-6).count();
    // proper crossings between edges of different tiles (grid of 2-unit boxes)
    let mut grid: HashMap<(i64, i64), Vec<(u32, [f64; 2], [f64; 2])>> = HashMap::new();
    for (a, v) in verts.iter().enumerate() {
        let n = v.len();
        for i in 0..n {
            let (p, q) = (v[i].1, v[(i + 1) % n].1);
            let (x0, x1) = ((p[0].min(q[0]) / 2.0).floor() as i64, (p[0].max(q[0]) / 2.0).floor() as i64);
            let (y0, y1) = ((p[1].min(q[1]) / 2.0).floor() as i64, (p[1].max(q[1]) / 2.0).floor() as i64);
            for x in x0..=x1 { for y in y0..=y1 { grid.entry((x, y)).or_default().push((a as u32, p, q)); } }
        }
    }
    let mut crossings = 0u64;
    for segs in grid.values() {
        for i in 0..segs.len() {
            for j in i + 1..segs.len() {
                let ((a, p, q), (b, r, s)) = (segs[i], segs[j]);
                if a == b { continue; }
                let (d1, d2) = (cross(sub(q, p), sub(r, p)), cross(sub(q, p), sub(s, p)));
                let (d3, d4) = (cross(sub(s, r), sub(p, r)), cross(sub(s, r), sub(q, r)));
                let eps = 1e-7;
                if ((d1 > eps && d2 < -eps) || (d1 < -eps && d2 > eps)) && ((d3 > eps && d4 < -eps) || (d3 < -eps && d4 > eps)) { crossings += 1; }
            }
        }
    }
    println!("geometry: directed edges used by two tiles {dup_directed}; adjacencies not edge to edge {bad_glue}; proper crossings of edges of different tiles {crossings} (counted once per grid box); interior vertices {} with corners not summing to 360 degrees {bad_angle}; clockwise tiles {clockwise}",
        interior.len());

    // 3. balls against the atlas
    for &r in &rs {
        let forms = atlas_forms(&ctx, r);
        let (mut checked, mut found, mut with_boundary, mut with_boundary_found) = (0u64, 0u64, 0u64, 0u64);
        let mut distinct: HashSet<Vec<CanonTile>> = HashSet::new();
        let mut missing: Vec<u32> = Vec::new();
        for (c, cell) in cells.iter().enumerate() {
            if cell.dist + r + 1 > radius { continue; }
            let mut order: Vec<(u32, u32)> = vec![(c as u32, 0)];
            let mut index: HashMap<u32, u32> = HashMap::from([(c as u32, 0)]);
            let mut i = 0;
            while i < order.len() && order[i].1 <= r {
                let (id, d) = order[i];
                for &(b, _, _) in &cells[id as usize].adj {
                    let next = order.len() as u32;
                    if *index.entry(b).or_insert(next) == next { order.push((b, d + 1)); }
                }
                i += 1;
            }
            let inball = i;
            let mut crosses = false;
            let form: Vec<CanonTile> = (0..inball)
                .map(|k| {
                    let t = &cells[order[k].0 as usize];
                    assert!(!t.adj.is_empty(), "ball tile not expanded");
                    let row = t.adj.iter().map(|&(b, back, acc)| {
                        let j = index[&b];
                        if order[j as usize].1 <= r { if !acc { crosses = true; } Some((j, back)) } else { None }
                    }).collect();
                    (t.ty, t.class, row)
                })
                .collect();
            checked += 1;
            let ok = forms.contains(&form);
            if ok { found += 1 } else { missing.push(c as u32) }
            if crosses { with_boundary += 1; if ok { with_boundary_found += 1 } }
            distinct.insert(form);
        }
        println!("R={r}: atlas balls {}; cells checked {checked}; found in the atlas {found}; balls containing an adjacency that never accepts {with_boundary}, of which found {with_boundary_found}; distinct balls in the patch {}",
            forms.len(), distinct.len());
        for c in missing.iter().take(5) {
            println!("  MISSING: cell {c} at distance {} address {}", cells[*c as usize].dist, cells[*c as usize].addr.display(cs));
        }
    }
}
