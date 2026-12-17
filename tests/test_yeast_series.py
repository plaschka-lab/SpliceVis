"""Check released yeast network evidence against atlas assets."""
from collections import Counter
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def series(name):
    html = (ROOT / f'web/{name}-series.html').read_text()
    return json.JSONDecoder().raw_decode(html.split('const db=', 1)[1])[0]


class YeastSeries(unittest.TestCase):
    def test_inventory(self):
        db = series('yeast')
        records = json.loads((ROOT / 'data/structures.json').read_text())['records']
        yeast = {r['pdb_id']: r['species'] for r in records
                 if r['species'] in ('S. cerevisiae', 'S. pombe') and r['rnas']}
        self.assertEqual(yeast, {p: r['species'] for p, r in db.items() if r.get('species')})
        self.assertEqual(series('human'), {p: r for p, r in db.items() if not r.get('species')})
        for p in yeast:
            with self.subTest(pdb=p):
                net = json.loads((ROOT / 'web/rna-networks' / (p + '.json')).read_text())
                nodes = db[p]['nodes']
                expected = Counter((c['id'], seq, str(auth) + ins)
                                   for c in net['chains'] for seq, auth, ins, *_ in c['nodes'])
                if p == '5nrl':
                    # Three model-1 pseudouridines missing from the original atlas JSON.
                    for i in (35, 42, 44):
                        expected['2', i, str(i)] = 1
                self.assertEqual(expected, Counter((v[4], v[6], v[7]) for v in nodes if v[8]))
                for (a, b, t, visible), call in zip(db[p]['edges'], net['pairs'], strict=True):
                    x, y = nodes[a], nodes[b]
                    self.assertEqual(call, [[x[4], x[6]], [y[4], y[6]], t])
                    self.assertEqual((x[8], y[8]), (2, 2))
                    if t == 'cWW' and x[4] != y[4]:
                        self.assertTrue(visible)
                        self.assertAlmostEqual((x[0]-y[0])**2 + (x[1]-y[1])**2, 4, places=4)
