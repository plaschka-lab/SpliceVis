"""Catch stale browser code in the files actually launched by public CXC scripts."""
import ast
import json
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MARKER = '# Embedded named-selection specification for remote execution from GitHub.\n'

class EmbeddedBrowserTests(unittest.TestCase):
    def test_downloaded_browsers_match_shared_helper(self):
        records = {r["pdb_id"]: r for r in json.loads((ROOT / "data/structures.json").read_text())["records"]}
        count = 0
        for folder in ('scripts', 'scripts_systematic', 'scripts_with_primary_maps', 'scripts_systematic_with_primary_maps'):
            helper = (ROOT / folder / 'named_selection_browser.py').read_text()
            expected = helper.split('\nif "session" in globals() and len(sys.argv) > 1:')[0].strip()
            for path in (ROOT / folder / 'selection_browser_scripts').glob('*.py'):
                with self.subTest(script=str(path.relative_to(ROOT))):
                    text = path.read_text()
                    self.assertEqual(text.split(MARKER, 1)[0].strip(), expected)
                    tree = ast.parse(text)
                    pdb = path.name.removesuffix('_selection_browser.py')
                    record = records[pdb]
                    expected_pages = {a["alignment_html"] for sub in record["substrate_types"]
                                      for a in sub.get("pairwise_alignments", []) if a.get("alignment_html")}
                    expected_pages.update(a["alignment_html"] for a in record["snrna_alignments"] if a.get("alignment_html"))
                    payload = next(n.value.value for n in tree.body if isinstance(n, ast.Assign)
                                   and getattr(n.targets[0], 'id', '') == '_EMBEDDED_SPEC_JSON')
                    pages = json.loads(payload)["alignments"]
                    found = []
                    for page in pages:
                        url = urlsplit(page["url"])
                        self.assertTrue(page["label"])
                        self.assertEqual((url.scheme, url.netloc), ("https", "plaschka-lab.github.io"))
                        relative = url.path.removeprefix("/SpliceVis/")
                        self.assertTrue((ROOT / relative).is_file())
                        query = {"viewer": ["chimerax"]}
                        if folder.startswith("scripts_systematic"):
                            query["chain_ids"] = ["systematic"]
                        self.assertEqual(parse_qs(url.query), query)
                        found.append(relative)
                    self.assertCountEqual(found, expected_pages)
                    self.assertIn('apply_ribbon_preset(session, spec, "detail", bound_model)', text)
                    self.assertIn('QPushButton("Thick", parent)', text)
                    self.assertIn('QPushButton("Fit structure", parent)', text)
                    self.assertIn('open_selection_browser(session, _spec_path)', text)
                    count += 1
        self.assertGreater(count, 500)
