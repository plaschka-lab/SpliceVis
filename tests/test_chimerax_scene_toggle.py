"""Visibility controls must not reset cameras or alter model transforms/styles."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'web/comparison-scene.py'
if not TEMPLATE.exists():
    TEMPLATE = ROOT.parent / 'web/comparison-scene.py'

class SceneToggleTests(unittest.TestCase):
    def test_cycles_visible_models_and_skips_closed_models(self):
        tree = ast.parse(TEMPLATE.read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_show_scene_models')
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(TEMPLATE), 'exec'), namespace)
        show = namespace['_show_scene_models']
        models = [SimpleNamespace(name=name, display=True, deleted=False) for name in ['7AAV', '5GM6', '5GMK']]
        for name in ['7AAV', '5GM6', '5GMK', '7AAV']:
            self.assertEqual(show(models, toggle=True), name)
            self.assertEqual([m.name for m in models if m.display], [name])
        models[1].deleted = True
        self.assertEqual(show(models, toggle=True), '5GMK')
        self.assertEqual(show(models), 'All models')
        self.assertTrue(models[0].display and models[2].display)
        for m in models:
            m.display = False
        self.assertEqual(show(models, toggle=True), '7AAV')
        for m in models:
            m.deleted = True
        self.assertEqual(show(models, toggle=True), 'Models closed')
