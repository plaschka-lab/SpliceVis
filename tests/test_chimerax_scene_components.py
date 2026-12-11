"""Component identities and zoom selection remain separate from styling state."""
import ast
from pathlib import Path
import unittest
ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'web/comparison-scene.py'
if not TEMPLATE.exists():
    TEMPLATE = ROOT.parent / 'web/comparison-scene.py'
source = ast.parse(TEMPLATE.read_text())
namespace = {}
names = {'_query_key', '_initial_component_ids', '_match_components'}
exec(compile(ast.Module(body=[n for n in source.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[]), str(TEMPLATE), 'exec'), namespace)

def component(id, key, chain, **extra):
    return dict(id=id, label=id, keys=[key] if key else [], queries=[{'auth_asym_id':chain}], **extra)

class ComponentTests(unittest.TestCase):
    def test_curated_identity_matches_across_different_chain_ids(self):
        source = {'components':[component('prpf8','protein:PRPF8','A'),component('local','','B')]}
        target = {'components':[component('prpf8','protein:PRPF8','Z'),component('same_chain','protein:OTHER','A')]}
        rows, missing = namespace['_match_components'](source, {'prpf8','local'}, target)
        self.assertEqual([r['id'] for r in rows], ['prpf8'])
        self.assertEqual(rows[0]['queries'], [{'auth_asym_id':'Z'}])
        self.assertEqual(missing, ['local'])
        rows, missing = namespace['_match_components'](source, {'local'}, source)
        self.assertEqual([r['id'] for r in rows], ['local'])
        self.assertFalse(missing)

    def test_parent_selection_does_not_replace_or_check_subfeatures(self):
        group = component('rna','rna:substrate','G')
        feature = component('exon','rna:substrate:exon_5','G')
        feature['queries'][0].update(beg_auth_seq_id=1,end_auth_seq_id=12)
        entry = {'components':[group,feature], 'selection':{'queries':[{'auth_asym_id':'G','color':'#ffffff'}]}}
        self.assertEqual(namespace['_initial_component_ids'](entry), {'rna'})
        rows, missing = namespace['_match_components'](entry, {'rna','exon'}, {'components':[group]})
        self.assertEqual([r['id'] for r in rows], ['rna'])
        self.assertEqual(missing, ['exon'])
