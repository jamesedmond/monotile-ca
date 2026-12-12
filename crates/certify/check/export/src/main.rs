//! Export, for the hat and spectre systems the project uses, everything the placement check of
//! (T1) reads: the geometric source as the library holds it in memory, the two combinatorial
//! systems (unrefined and refined), the refinement map between their tile names, and the
//! recogniser from which the transducer is built in the same process.
//!
//! usage: t1export OUTDIR
use std::fs;

use serde_json::{Map, Value, json};
use substitution_tiling_transducers::common::System;
use substitution_tiling_transducers::geometric::{Edge, GeomSystem};
use tiling_core::{Tiling, TilingFamily};

fn edge_json(gs: &GeomSystem, e: &Edge) -> Value {
    json!({ "type": gs.edgetypes[e.typ.0].name, "sense": e.sense, "rotation": e.rotation })
}

fn geom_json(gs: &GeomSystem) -> Value {
    let mut tiles = Map::new();
    for t in &gs.tiles {
        if let Some(outline) = &t.outline {
            let edges: Vec<Value> = outline.iter().map(|e| edge_json(gs, e)).collect();
            tiles.insert(t.name.clone(), json!({ "outline": edges }));
        }
    }
    let mut layers = Map::new();
    for l in &gs.layers {
        let mut edgevectors = Map::new();
        for (e, v) in &l.edgevectors {
            edgevectors.insert(
                gs.edgetypes[e.0].name.clone(),
                json!({ "coefficients": v.coefficients(), "float": v.to_float() }),
            );
        }
        let mut edgedeflations = Map::new();
        for (e, subs) in &l.edgedeflations {
            let subs: Vec<Value> = subs.iter().map(|s| edge_json(gs, s)).collect();
            edgedeflations.insert(gs.edgetypes[e.0].name.clone(), Value::Array(subs));
        }
        let mut subtiles = Map::new();
        for (t, subs) in &l.subtiles {
            let names: Vec<&str> = subs.iter().map(|s| gs.lookup_tile_name(*s)).collect();
            subtiles.insert(gs.lookup_tile_name(*t).to_string(), json!(names));
        }
        let mut adjacency = Map::new();
        for (t, m) in &l.adjacency {
            let mut pairs = Map::new();
            for (a, b) in m {
                pairs.insert(a.to_string(), json!(b.to_string()));
            }
            adjacency.insert(gs.lookup_tile_name(*t).to_string(), Value::Object(pairs));
        }
        let tile_names: Vec<&str> = l.tiles.iter().map(|t| gs.lookup_tile_name(*t)).collect();
        layers.insert(
            l.name.clone(),
            json!({
                "parent": l.parent.map(|p| gs.lookup_layer_name(p).to_string()),
                "tiles": tile_names,
                "reflecting": l.reflecting,
                "rotation": l.rotation.as_ref().map(|(r, order)| json!({ "coefficients": r.coefficients(), "order": order })),
                "edgevectors": edgevectors,
                "edgedeflations": edgedeflations,
                "subtiles": subtiles,
                "adjacency": adjacency,
            }),
        );
    }
    json!({
        "rotation_order": gs.rotation_order,
        "base_layer": gs.base_layer.map(|l| gs.lookup_layer_name(l).to_string()),
        "tiles": tiles,
        "layers": layers,
    })
}

fn main() {
    let out = std::env::args().nth(1).expect("output directory");
    fs::create_dir_all(&out).expect("create output directory");
    for (name, fam) in [("hat", TilingFamily::Hat), ("spectre", TilingFamily::Spectre)] {
        let tiling = Tiling::new(fam);
        let sys = tiling.system();
        fs::write(format!("{out}/{name}-geom.json"), serde_json::to_string_pretty(&geom_json(&sys.gs)).unwrap()).unwrap();
        fs::write(format!("{out}/{name}-cs-coarse.toml"), sys.cs_coarse.to_toml()).unwrap();
        fs::write(format!("{out}/{name}-cs-fine.toml"), sys.cs_fine.to_toml()).unwrap();
        fs::write(format!("{out}/{name}-recogniser.toml"), sys.recogniser_fine.to_toml(&sys.cs_fine)).unwrap();
        // The transducer the atlas runs (`sys.tr`), for ../../trcheck/trcheck.py.
        fs::write(format!("{out}/{name}-transducer.toml"), sys.tr.to_toml(&sys.cs_fine)).unwrap();
        let mut lines: Vec<String> = sys
            .rmap
            .new_to_old
            .iter()
            .map(|(new, (_layer, old))| {
                format!("{}\t{}", sys.cs_fine.lookup_tile_name(*new), sys.cs_coarse.lookup_tile_name(*old))
            })
            .collect();
        lines.sort();
        fs::write(format!("{out}/{name}-refinement.tsv"), lines.join("\n") + "\n").unwrap();
        println!(
            "{name}: recogniser {} states; {} refined and {} unrefined tile types; written to {out}",
            sys.recogniser_fine.all_states.len(),
            sys.cs_fine.tiles.len(),
            sys.cs_coarse.tiles.len()
        );
    }
}
