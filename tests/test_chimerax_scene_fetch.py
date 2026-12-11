"""Exercise the network branch without requiring a ChimeraX installation."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / 'web/comparison-scene.py').exists():
    ROOT = ROOT.parent


class SceneFetchTests(unittest.TestCase):
    def test_remote_download_is_opened_as_a_local_mmcif(self):
        with TemporaryDirectory() as folder:
            fetch = Mock(return_value=str(Path(folder) / 'cached.cif'))
            open_data = Mock(return_value=(['model'], 'loaded'))
            session = SimpleNamespace(open_command=SimpleNamespace(open_data=open_data))
            helper = self.helper(folder)
            with patch.dict(sys.modules, {'chimerax.core.fetch': SimpleNamespace(fetch_file=fetch)}):
                self.assertEqual(helper(session, '7aav'), (['model'], 'loaded'))
            self.assertEqual(fetch.call_args.args[1], 'https://www.ebi.ac.uk/pdbe/entry-files/download/7aav.cif')
            open_data.assert_called_once_with(str(Path(folder) / 'cached.cif'), format='mmCIF')

    def test_local_coordinates_do_not_download_and_fetch_failure_does_not_open(self):
        with TemporaryDirectory() as folder:
            local = Path(folder) / 'pdb/7aav.cif'
            local.parent.mkdir(); local.write_text('data_test')
            fetch, open_data = Mock(side_effect=RuntimeError('network failed')), Mock()
            session = SimpleNamespace(open_command=SimpleNamespace(open_data=open_data))
            helper = self.helper(folder)
            with patch.dict(sys.modules, {'chimerax.core.fetch': SimpleNamespace(fetch_file=fetch)}):
                helper(session, '7aav')
                fetch.assert_not_called()
                open_data.assert_called_once_with(str(local.resolve()), format='mmCIF')
                open_data.reset_mock()
                with self.assertRaisesRegex(RuntimeError, 'network failed'):
                    helper(session, '5gm6')
                open_data.assert_not_called()

    @staticmethod
    def helper(folder):
        tree = ast.parse((ROOT / 'web/comparison-scene.py').read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_open_coordinates')
        namespace = {'Path': Path, '__file__': str(Path(folder) / 'scene.py')}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<scene-helper>', 'exec'), namespace)
        return namespace['_open_coordinates']
