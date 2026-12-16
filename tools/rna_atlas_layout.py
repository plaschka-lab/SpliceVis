"""Generate helix-first RNA diagrams from the atlas's per-entry contact networks."""

import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
from rna_helix_layout import (
    BACT,
    crossings,
    ladders,
    landmarks,
    place,
    refine,
    sequences,
)
from rna_reviewed_networks import apply_pose, canonical_network
from rna_open_columns import bulge_single_insertions, coords, score, straighten, update


def topology(network):
    """Fingerprint only evidence used by a pose. Titles, colours and tips may change."""
    evidence = [
        [
            (c["id"], c["family"], [n[:4] for n in c["nodes"]])
            for c in network["chains"]
        ],
        network["pairs"],
    ]
    return hashlib.sha256(
        json.dumps(evidence, separators=(",", ":")).encode()
    ).hexdigest()


def reviewed_pose(network, drawing):
    if not drawing or drawing["topology"] != topology(network):
        return False
    for chain in network["chains"]:
        geom = drawing["chains"][chain["id"]]
        for node, xy in zip(chain["nodes"], geom["xy"], strict=True):
            node[4:] = xy
        for field in ("backbone_arcs", "backbone_cubics"):
            chain.pop(field, None)
            if geom.get(field):
                chain[field] = geom[field]
    for f in network["features"]:
        if (
            f["key"] == "U5_loop_I"
            and f["chain"] == drawing.get("loop_chain")
            and f["seq"] == drawing.get("old_register")
        ):
            f["seq"] = drawing["loop_register"]
    return True


def face_core(network):
    """Rotate a detached U5 module rigidly, preserving exon contacts and other domains."""
    u5 = [c for c in network["chains"] if c["family"] == "U5"]
    if len(u5) != 1:
        return
    cid = u5[0]["id"]
    seq = {n[0]: n[3] for n in u5[0]["nodes"]}
    starts = [
        i
        for i in seq
        if "".join(seq.get(j, "?") for j in range(i, i + 9))
        in ("GCCUUUUAC", "GCCUUUCAC")
    ]
    if len(starts) != 1:
        return
    k = starts[0]
    xy = coords(network)
    if (cid, k - 5) not in xy or (cid, k + 13) not in xy:
        return
    module = {cid}
    for _ in network["chains"]:
        for a, b, _ in network["pairs"]:
            if a[0] in module or b[0] in module:
                module.update((a[0], b[0]))
    if len(module) == len(network["chains"]) or any(
        c["id"] in module and c["id"] != cid and c["family"] != "substrate"
        for c in network["chains"]
    ):
        return
    tip = (xy[cid, k + 4] + xy[cid, k + 6]) / 2
    axis = tip - (xy[cid, k - 5] + xy[cid, k + 13]) / 2
    target = np.mean([v for (c, _), v in xy.items() if c not in module], axis=0) - tip
    delta = np.arctan2(target[1], target[0]) - np.arctan2(axis[1], axis[0])
    if np.cos(delta) > 0.91:
        return
    base = score(network)
    for fraction in (1, 0.75, 0.5, 0.25):
        a = delta * fraction
        rot = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])

        def turn(p):
            return np.round((np.asarray(p) - tip) @ rot + tip, 1).tolist()

        proposal = deepcopy(network)
        for ch in proposal["chains"]:
            if ch["id"] not in module:
                continue
            for n in ch["nodes"]:
                n[4:] = turn(n[4:])
            for params in ch.get("backbone_arcs", {}).values():
                params[3:] = turn(params[3:])
            for params in ch.get("backbone_cubics", {}).values():
                params[:] = turn(params[:2]) + turn(params[2:])
        if all(x <= y for x, y in zip(score(proposal), base)):
            network.update(proposal)
            return


def shared_columns(members):
    """Propose open columns on union evidence, then verify every individual map."""
    all_nodes = {}
    all_pairs = set()
    for network in members.values():
        for ch in network["chains"]:
            rows = all_nodes.setdefault(ch["id"], {})
            for row in ch["nodes"]:
                if rows.setdefault(row[0], row)[4:] != row[4:]:
                    raise ValueError("Bact series lacks common coordinates")
        all_pairs.update((tuple(a), tuple(b), t) for a, b, t in network["pairs"])
    union = {
        "chains": [
            {"id": c, "nodes": [deepcopy(ns[k]) for k in sorted(ns)]}
            for c, ns in all_nodes.items()
        ],
        "pairs": sorted(all_pairs),
    }
    original = coords(union)
    straighten(union)
    changes = {
        k: v for k, v in coords(union).items() if not np.array_equal(v, original[k])
    }
    if not changes:
        return members
    proposed = deepcopy(members)
    for pdb, network in proposed.items():
        update(network, changes)
        if any(a > b for a, b in zip(score(network), score(members[pdb]))):
            return members
    return proposed


def build(atlas, local, source_dir, out, *, audit=None):
    records = {
        r["pdb_id"]: r for r in json.loads(atlas.read_text())["records"] if r["rnas"]
    }
    source = {p: json.loads((source_dir / f"{p}.json").read_text()) for p in records}
    curated = json.loads(
        Path(__file__).with_name("rna_layouts").joinpath("reviewed.json").read_text()
    )
    registry_path = Path(__file__).with_name("rna_layouts") / "contact-networks.json"
    registry = json.loads(registry_path.read_text())
    refs = {p: deepcopy(source[p]) for p in ("5mps", "8i0u", "8h6l")}
    reviewed_pose(refs["5mps"], curated.get("5mps"))
    registers = {p: sequences(r, atlas.parents[1]) for p, r in records.items()}
    out.mkdir(parents=True, exist_ok=True)
    shared = shared_columns({p: source[p] for p in sorted(BACT)})
    stats = {}
    results = {}
    for pdb, record in records.items():
        original = source[pdb]
        baseline = score(original)
        network = deepcopy(original)
        register = registry["registers"].get(pdb)
        if register:
            for feature in network["features"]:
                if (feature["key"] == "U5_loop_I" and feature["chain"] == register["chain"]
                        and feature["seq"] == register["old"]
                        and topology(network) == register["topology"]):
                    feature["seq"] = register["seq"]
        signature, order = canonical_network(network)
        if signature in registry["poses"]:
            apply_pose(network, order, registry["poses"][signature])
            method = "reviewed contact network"
        elif reviewed_pose(network, curated.get(pdb)):
            method = "reviewed"
        elif pdb in BACT:
            # Base builder places these five maps on a single union of contacts.
            network = shared[pdb]
            method = "shared Bact series"
        else:
            method = "entry contacts"
            if network["pairs"] and pdb not in ("8h6l", "5gmk"):
                pre = any(c["family"] in ("U4", "U4atac") for c in network["chains"])
                ref = (
                    "8h6l"
                    if pre
                    else ("5mps" if record["species_code"] == "YEAST" else "8i0u")
                )
                known = landmarks(network, registers[pdb], refs[ref], registers[ref])
                if pre and record["species_code"] == "YEAST":
                    u5 = {c["id"] for c in network["chains"] if c["family"] == "U5"}
                    yeast = landmarks(
                        network, registers[pdb], refs["5mps"], registers["5mps"]
                    )
                    known.update(
                        {
                            k: np.asarray(pt) + [0, 650]
                            for k, pt in yeast.items()
                            if k[0] in u5
                        }
                    )
                blocks = ladders(network)
                if blocks:
                    proposal = place(network, blocks, known)
                    if crossings(proposal) > min(8, crossings(network)):
                        for anchors, extend in [(known, True), ({}, False)]:
                            alternate = place(network, blocks, anchors, extend)
                            if crossings(alternate) < crossings(proposal):
                                proposal = alternate
                    refine(proposal, local, atlas.parents[1])
                    if all(a <= b for a, b in zip(score(proposal), baseline)):
                        network = proposal
                        method = "helix-first"
            face_core(network)
            straighten(network)
            bulge_single_insertions(network)
        result = score(network)
        if result[0]:
            raise ValueError(f"{pdb}: overlapping base positions")
        if topology(network) != topology(original):
            raise ValueError(f"{pdb}: layout changed the evidence")
        stats[pdb] = {"method": method, "before": baseline, "after": result}
        results[pdb] = network
        print(pdb, method, result, flush=True)
    for pdb, network in results.items():
        path = out / f"{pdb}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(network, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
        tmp.replace(path)
    if audit:
        audit.write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "local", "source-dir", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--audit", type=Path)
    args = parser.parse_args()
    build(args.atlas, args.local, args.source_dir, args.out, audit=args.audit)
