"""Protect approved poses, typed contacts and residue registration on rebuilds."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" if (ROOT / "tools").exists() else ROOT))
from rna_reviewed_networks import apply_pose, canonical_network, extract_pose


class ReviewedNetworks(unittest.TestCase):
    def test_every_published_network_uses_its_reviewed_pose(self):
        if not (ROOT / "data/structures.json").exists():
            self.skipTest("Run in the built atlas")
        registry = json.loads((ROOT / "tools/rna_layouts/contact-networks.json").read_text())
        for path in sorted((ROOT / "web/rna-networks").glob("*.json")):
            with self.subTest(pdb=path.stem):
                network = json.loads(path.read_text())
                signature, order = canonical_network(network)
                self.assertIn(signature, registry["poses"])
                self.assertEqual(extract_pose(network, order), registry["poses"][signature])

    def test_renamed_chains_and_author_numbers_reuse_routing(self):
        source = {
            "chains": [
                {"id": "Q", "family": "U6", "nodes": [[1, 21, "", "A", 0, 0], [3, 23, "", "U", 20, 0]],
                 "backbone_cubics": {"3": [5, 5, 15, 5]}},
                {"id": "X", "family": "U2", "nodes": [[1, -3, "", "A", 0, 40]]},
            ],
            "pairs": [[["Q", 1], ["X", 1], "tWH"]], "features": [],
        }
        target = deepcopy(source)
        first, second = target["chains"]
        first.update(id="A", nodes=[[10, 4, "", "G", 4, 8], [14, 8, "", "U", 6, 8]])
        second.update(id="Z", nodes=[[9, 41, "A", "A", 7, 9]])
        target["chains"].reverse()
        target["pairs"] = [[["Z", 9], ["A", 10], "tHW"]]
        signature, order = canonical_network(source)
        new_signature, new_order = canonical_network(target)
        self.assertEqual(signature, new_signature)
        pose = extract_pose(source, order)
        apply_pose(target, new_order, pose)
        self.assertEqual(pose, extract_pose(target, new_order))
        self.assertEqual(first["backbone_cubics"], {"14": [5, 5, 15, 5]})
        self.assertEqual(second["nodes"][0][:4], [9, 41, "A", "A"])
        target["pairs"][0][2] = "tWH"
        self.assertNotEqual(signature, canonical_network(target)[0])
