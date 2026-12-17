"""Validate the per-model evidence and the within-species reference frame."""

from collections import Counter
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AdditionalSeries(unittest.TestCase):
    def test_sites_and_contacts(self):
        src = (ROOT / "web/remaining-series.html").read_text()
        db = json.JSONDecoder().raw_decode(src.split("const db=", 1)[1])[0]
        rows = {p: r for p, r in db.items() if r.get("species")}
        records = json.loads((ROOT / "data/structures.json").read_text())["records"]
        self.assertEqual(
            set(rows),
            {
                r["pdb_id"]
                for r in records
                if r["rnas"]
                and r["species"] in ("Chaetomium thermophilum", "L. tarentolae", "C. reinhardtii")
            },
        )
        frame = {}
        for pdb, row in rows.items():
            with self.subTest(pdb=pdb):
                net = json.loads((ROOT / f"web/rna-networks/{pdb}.json").read_text())
                nodes = row["nodes"]
                self.assertEqual(
                    Counter(
                        (c["id"], seq, str(num) + ins)
                        for c in net["chains"]
                        for seq, num, ins, *_ in c["nodes"]
                    ),
                    Counter((v[4], v[6], v[7]) for v in nodes if v[8]),
                )
                for v in nodes:
                    if v[3].startswith("U"):
                        self.assertEqual(frame.setdefault((row["species"], v[3], v[5]), v[:2]), v[:2])
                for i, j in row["back"]:
                    a, b = nodes[i], nodes[j]
                    self.assertAlmostEqual((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2, 1, places=4)
                for (i, j, t, show), pair in zip(row["edges"], net["pairs"], strict=True):
                    a, b = nodes[i], nodes[j]
                    self.assertEqual(pair, [[a[4], a[6]], [b[4], b[6]], t])
                    self.assertEqual((a[8], b[8]), (2, 2))
                    if t == "cWW":
                        self.assertTrue(show)
                        self.assertAlmostEqual((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2, 4, places=4)

    def test_published_series_cover_atlas(self):
        # Human controls are embedded in each comparison viewer. Catch stale copies
        # and entries accidentally left on the legacy viewer after an update.
        records = json.loads((ROOT / "data/structures.json").read_text())["records"]
        expected = {r["pdb_id"]: r for r in records if r["rnas"]}
        found = {}
        for series in ("human", "yeast", "elegans", "remaining"):
            html = (ROOT / f"web/{series}-series.html").read_text()
            db = json.JSONDecoder().raw_decode(html.split("const db=", 1)[1])[0]
            self.assertNotIn(" · Local review", html)
            if series == "human":
                human = db
            else:
                self.assertEqual(human.keys(), {k for k, v in db.items() if not v.get("species")})
                for k, row in human.items():
                    self.assertTrue(db[k] == row, f"Stale human comparison in {series} for {k}")
            for pdb, row in db.items():
                if not row.get("nodes") or (series != "human" and not row.get("species")):
                    continue
                self.assertNotIn(pdb, found)
                self.assertEqual(row.get("species", "Human"), expected[pdb]["species"])
                self.assertEqual(row["state"], expected[pdb]["state"])
                found[pdb] = series + "-series"
        self.assertEqual(found.keys(), expected.keys())
        for spec in ROOT.glob("scripts*/selector_specs/*_selections.json"):
            data = json.loads(spec.read_text())
            self.assertEqual(data.get("rna_2d", {}).get("viewer"), found.get(data["pdb_id"]), spec)
