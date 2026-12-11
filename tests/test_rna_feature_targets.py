"""Check release annotation links against the actual SVG residue identifiers."""
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
class RnaFeatureTargetsTest(unittest.TestCase):
    def test_u11_recognition_region_matches_deposited_residue_queries(self):
        targets = json.loads((ROOT / 'web/rna-feature-targets.json').read_text())
        records = {r['pdb_id']: r for r in json.loads((ROOT / 'data/structures.json').read_text())['records']}
        for pdb, chain, expected in [('8r7n','A',[5,6,7]),('9gcl','A',[5,6,7]),('9gbw','R',list(range(1,8))),('9gbz','R',list(range(1,8)))]:
            with self.subTest(pdb=pdb):
                target = next(f for f in targets[pdb] if f['label'].startswith("U11 5'SS recog."))
                self.assertEqual(target['chain'], chain)
                svg = ET.parse(ROOT / records[pdb]['rna_2d']['svg'])
                self.assertIn(target['label'],[e.text for e in svg.iter() if e.get('class')=='feature-label'])
                selected=[]
                for e in svg.iter():
                    if e.get('class')!='base': continue
                    title=next((x.text for x in e if x.tag.endswith('title')),'')
                    m=re.fullmatch(r'/([^\s]+) seq (\d+) auth (-?\d+)',title)
                    if m and m[1]==chain and any(a<=int(m[2])<=b for a,b in target['ranges']):selected.append(int(m[3]))
                self.assertEqual(sorted(set(selected)),expected)
                f=next(f for f in records[pdb]['molstar_feature_selections'] if f['feature']=='U11_5prime_5SS_recognition')
                query_residues=sorted({n for q in f['queries'] for n in range(q['beg_auth_seq_id'],q['end_auth_seq_id']+1) if q['auth_asym_id']==chain})
                self.assertEqual(query_residues,expected)

if __name__=='__main__':unittest.main()
