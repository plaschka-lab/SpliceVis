"""Protect the reviewed human coordinates and their experimental mappings."""
from collections import Counter
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HumanSeries(unittest.TestCase):
    def test_inventory(self):
        text = (ROOT / 'web/human-series.html').read_text()
        db, _ = json.JSONDecoder().raw_decode(text.split('const db=', 1)[1])
        records = json.loads((ROOT / 'data/structures.json').read_text())['records']
        self.assertEqual({r['pdb_id'] for r in records if r['species'] == 'Human' and r['rnas']},
                         {p for p, r in db.items() if r.get('nodes')})
        frozen = None
        for p, r in db.items():
            if not r.get('nodes'):
                continue
            with self.subTest(pdb=p):
                net = json.loads((ROOT / 'web/rna-networks' / (p + '.json')).read_text())
                nodes = r['nodes']
                modelled = Counter((n[4], n[6], n[7]) for n in nodes if n[8])
                self.assertEqual(modelled, Counter(
                    (chain['id'], seq, str(auth) + ins) for chain in net['chains']
                    for seq, auth, ins, *_ in chain['nodes']))
                calls = Counter((a, i, b, j, t) for (a, i), (b, j), t in net['pairs'])
                self.assertEqual(calls, Counter(
                    (nodes[i][4], nodes[i][6], nodes[j][4], nodes[j][6], t)
                    for i, j, t, _ in r['edges']))
                self.assertTrue(all(nodes[i][8] == nodes[j][8] == 2 for i, j, *_ in r['edges']))
                if r['state'] in {'Bact', 'C', 'C*', 'P', 'ILS/disassembly'} and any(n[3] == 'U6' for n in nodes):
                    core = {(n[3], n[5]): n[:2] for n in nodes if
                            n[3] == 'U6' and 41 <= n[5] <= 97 or n[3] == 'U2' and 1 <= n[5] <= 28}
                    self.assertEqual(len(core), 85)
                    frozen = frozen or core
                    self.assertEqual(core, frozen)
