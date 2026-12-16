"""Record a visually reviewed drawing after checking it against the generated draft."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path

from rna_open_columns import score
from rna_reviewed_networks import apply_pose, canonical_network, extract_pose


def record(draft_path, reviewed_path, registry_path):
    draft, reviewed, registry = [json.loads(p.read_text()) for p in (draft_path, reviewed_path, registry_path)]
    signature, order = canonical_network(reviewed)
    if signature != canonical_network(draft)[0]:
        raise ValueError("The reviewed drawing has different backbone or contact evidence.")
    pose = extract_pose(reviewed, order)
    rebuilt = deepcopy(draft)
    apply_pose(rebuilt, order, pose)
    if rebuilt != reviewed:
        raise ValueError("The drawing changes entry data beyond the layout.")
    if score(reviewed)[0]:
        raise ValueError("Overlapping nucleotide positions remain.")
    if signature in registry["poses"] and registry["poses"][signature] != pose:
        raise ValueError("This network already has a different reviewed layout. Review the affected entries together.")
    registry["poses"][signature] = pose
    tmp = registry_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(registry, separators=(",", ":"), sort_keys=True) + "\n")
    tmp.replace(registry_path)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("reviewed", type=Path)
    parser.add_argument("--registry", type=Path, default=Path(__file__).with_name("rna_layouts") / "contact-networks.json")
    args = parser.parse_args()
    record(args.draft, args.reviewed, args.registry)
