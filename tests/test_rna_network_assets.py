"""Public release invariants for the linked RNA maps."""
from pathlib import Path
import json
import math
import unittest


class RnaNetworkAssets(unittest.TestCase):
    def test_all_rna_entries_have_resolvable_networks(self):
        root=Path(__file__).resolve().parents[1]
        if not (root/'data/structures.json').exists():
            self.skipTest('Run this release check in the built public atlas')
        records=json.loads((root/'data/structures.json').read_text())['records']
        folder=root/'web/rna-networks'
        self.assertEqual({p.stem for p in folder.glob('*.json')},{r['pdb_id'] for r in records if r['rnas']})
        for r in records:
            if not r['rnas']:continue
            with self.subTest(pdb=r['pdb_id']):
                net=json.loads((folder/(r['pdb_id']+'.json')).read_text())
                self.assertEqual(net['pdb'],r['pdb_id'])
                ids=set()
                cells={}
                for ch in net['chains']:
                    for seq,auth,ins,base,x,y in ch['nodes']:
                        self.assertNotIn((ch['id'],seq),ids)
                        self.assertTrue(math.isfinite(x) and math.isfinite(y))
                        self.assertIsInstance(auth,int)
                        ids.add((ch['id'],seq))
                        cell=(math.floor(x/15),math.floor(y/15))
                        for dx in (-1,0,1):
                            for dy in (-1,0,1):
                                for point in cells.get((cell[0]+dx,cell[1]+dy),()):
                                    self.assertGreaterEqual(math.dist(point,(x,y)),15)
                        cells.setdefault(cell,[]).append((x,y))
                    ends={row[0] for row in ch['nodes'][1:]}
                    for kind,size in [('backbone_arcs',5),('backbone_cubics',4)]:
                        for seq,params in ch.get(kind,{}).items():
                            self.assertIn(int(seq),ends)
                            self.assertEqual(len(params),size)
                            self.assertTrue(all(math.isfinite(x) for x in params))
                self.assertTrue(ids)
                for a,b,kind in net['pairs']:
                    self.assertIn(tuple(a),ids);self.assertIn(tuple(b),ids)
                for f in net['features']:
                    self.assertTrue(f['tip'] and f['seq'])
                    self.assertTrue(all((f['chain'],s) in ids for s in f['seq']))


    def test_5mps_uses_curated_chain_identity_and_colour(self):
        path = Path(__file__).resolve().parents[1] / 'web/rna-networks/5mps.json'
        if not path.exists():
            self.skipTest('Run in the built public atlas')
        net = json.loads(path.read_text())
        chains = {ch['id']: ch for ch in net['chains']}
        self.assertEqual(chains['6']['family'], 'U6')
        self.assertEqual(chains['6']['name'], 'U6 snRNA')
        self.assertEqual(chains['6']['color'].upper(), '#EF4444')
        self.assertEqual(chains['I']['color'].upper(), '#303030')
        self.assertTrue(any(f['chain'] == 'E' and f.get('color') == '#FF9D00'
                            for f in net['features']))


    def test_bact_uses_one_reference_map(self):
        folder=Path(__file__).resolve().parents[1]/'web/rna-networks'
        if not folder.exists():
            self.skipTest('Run in the built public atlas')
        observed={}
        for pdb in ('8i0r','8i0s','8i0t','8i0u','8i0v'):
            for chain in json.loads((folder/(pdb+'.json')).read_text())['chains']:
                for seq,auth,ins,base,x,y in chain['nodes']:
                    self.assertEqual(observed.setdefault((chain['id'],seq),(x,y)),(x,y))

    def test_equal_unpaired_columns_in_the_6exn_branch_helix(self):
        path = Path(__file__).resolve().parents[1] / 'web/rna-networks/6exn.json'
        if not path.exists():
            self.skipTest('Run in the built public atlas')
        net = json.loads(path.read_text())
        xy = {(ch['id'], n[0]): n[4:] for ch in net['chains'] for n in ch['nodes']}
        contacts = {frozenset((tuple(a), tuple(b))) for a, b, _ in net['pairs']}
        for start, opposite in [(39, 65), (42, 62), (44, 60)]:
            for chain, n, direction in [('2', start, 1), ('I', opposite, -1)]:
                left, middle, right = [xy[chain, n + i * direction] for i in range(3)]
                midpoint = [(a + b) / 2 for a, b in zip(left, right)]
                self.assertLess(math.dist(middle, midpoint), 0.2)
            for i in range(3):
                rung = frozenset((('2', start + i), ('I', opposite - i)))
                self.assertEqual(rung in contacts, i != 1)
