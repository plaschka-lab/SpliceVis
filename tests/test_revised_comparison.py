"""Validate the reported three-structure comparison against current deposited CA atoms."""
import json
import math
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class RevisedComparisonTests(unittest.TestCase):
    def test_current_9fmd_probes_and_all_three_pair_fits(self):
        manifest = json.loads((ROOT / 'data/comparison-alignments.json').read_text())
        fixture = json.loads((ROOT / 'tests/fixtures/8i0v-8i0w-9fmd-ca.json').read_text())
        atoms = {pdb: {(row[0], row[1]): row[2:] for row in rows} for pdb, rows in fixture['atoms'].items()}
        for pdb, positions in atoms.items():
            for probe in manifest['probes'][pdb]:
                if probe['anchor'] != 'PRPF8':
                    continue
                actual = positions[(probe['auth_seq_id'], probe['ins_code'])]
                self.assertLess(math.dist(actual, [probe[c] for c in 'xyz']), .05, pdb)
        for key in ['8i0v:8i0w', '8i0v:9fmd', '8i0w:9fmd']:
            pair = manifest['pairs'][key]
            self.assertTrue(pair['supported'], (key, pair.get('reason')))
            self.assertEqual(pair['anchor'], 'PRPF8')
            matrix = pair['matrix']
            errors = []
            mapping = pair['fit_mapping']
            pairs = [(r+i, '', m+i, '') for r, m, n in mapping['ranges'] for i in range(n)] + mapping['insertions']
            for r, ri, m, mi in pairs:
                reference = atoms[pair['reference']][(r, ri)]
                mobile = atoms[pair['mobile']][(m, mi)]
                moved = [sum(matrix[k*4+j] * mobile[k] for k in range(3)) + matrix[12+j] for j in range(3)]
                errors.append(math.dist(reference, moved)**2)
            self.assertEqual(len(errors), pair['fit_residues'])
            self.assertAlmostEqual(math.sqrt(sum(errors) / len(errors)), pair['rmsd'], delta=.0001)
            self.assertLess(pair['rmsd'], 3)
