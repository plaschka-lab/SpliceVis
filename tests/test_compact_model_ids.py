"""Check the model references in the files used by Copy script and offline setup."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from compact_model_ids import compact_script
from setup_offline import rewrite_script_text


class CompactModelIds(unittest.TestCase):
    def test_all_structure_downloads_use_session_slots(self):
        maps = json.loads((ROOT / 'data/structures.json').read_text())['primary_map_scripts']
        for path in ROOT.glob('scripts*/**/*.cxc'):
            script = path.read_text()
            if not re.search(r'^.*open .+ id .+ name ', script, re.M):
                continue
            with self.subTest(path=path):
                roots = re.search(r'^svmodel begin (.+)$', script, re.M)[1].split()
                self.assertEqual(len(roots), len(set(roots)))
                self.assertEqual(script, compact_script(script))
                for root in roots:
                    self.assertNotRegex(script, rf'(?m)^[^#\n].*?(?:#| id ){root}\.\d')
                if path.parent.name == 'scripts_with_primary_maps':
                    self.assertEqual(script, maps[path.stem])

    def test_composite_alignment_targets_and_local_helpers(self):
        pair = next((ROOT / 'scripts/composite').glob('*8y6o*8y7e*.cxc'))
        local = rewrite_script_text(pair.read_text(), Path('/tmp/data with spaces'), True)
        self.assertIn('bring #$2.1', local)
        self.assertIn('8y6o_vs_minx_u12_280.modelled.html?viewer=chimerax&model_id=$1.1', local)
        self.assertIn('8y7e_vs_minx_u12_280.modelled.html?viewer=chimerax&model_id=$2.1', local)
        self.assertNotIn('https://', local)
        self.assertIn('svmodel run open "', local)

    def test_color_literals_survive_matching_root_numbers(self):
        script = 'open 8h6l id 370.1 name 8H6L\nrename #370 B\ncolor #370.1/A #370\n'
        result = compact_script(script)
        self.assertIn('rename #$1 B', result)
        self.assertIn('color #$1.1/A #370', result)
