"""Return exports must include hidden rigs and restore visibility on failure."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import subprocess


ROOT = Path(__file__).resolve().parents[2]
tree = ast.parse((ROOT / 'blender/addons/cascadeur_scene_bridge/cascadeur_scene.py').read_text())
function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_export_return')


class ReturnVisibilityTest(unittest.TestCase):
    def exercise(self, fail=False):
        layers = {1: SimpleNamespace(is_visible=False), 2: SimpleNamespace(is_visible=True)}
        exports = []
        editor = SimpleNamespace(set_visible_for_layer=lambda value, key: setattr(layers[key], 'is_visible', value))
        model = SimpleNamespace(layers_editor=lambda: editor)
        def modify(label, callback):
            callback(model, None, None)
            return True
        domain = SimpleNamespace(layers_viewer=lambda: SimpleNamespace(layers_map=lambda: layers), modify=modify)
        def export(path):
            exports.append(path)
            self.assertTrue(all(layer.is_visible for layer in layers.values()))
            if fail:
                raise RuntimeError('FBX export failed')
        loader = SimpleNamespace(set_settings=lambda settings: self.assertTrue(settings.bake_animation),
                                 export_all_objects=export)
        namespace = {'_loader': lambda target: loader,
                     'csc': SimpleNamespace(fbx=SimpleNamespace(FbxSettings=SimpleNamespace))}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<export_return>', 'exec'), namespace)
        target = SimpleNamespace(domain_scene=lambda: domain)
        if fail:
            with self.assertRaisesRegex(RuntimeError, 'FBX export failed'):
                namespace['_export_return'](target, Path('return.fbx'))
        else:
            namespace['_export_return'](target, Path('return.fbx'))
        self.assertEqual(exports, ['return.fbx'])
        self.assertFalse(layers[1].is_visible)
        self.assertTrue(layers[2].is_visible)

    def test_includes_hidden_character_and_restores_visibility(self):
        self.exercise()

    def test_failed_export_restores_visibility(self):
        self.exercise(fail=True)


class WindowsLaunchTest(unittest.TestCase):
    def test_activation_is_finished_before_the_script_can_be_sent(self):
        source = ast.parse((ROOT / 'blender/addons/cascadeur_bridge/utils/csc_handling.py').read_text())
        cls = next(n for n in source.body if isinstance(n, ast.ClassDef))
        start = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'start_cascadeur')
        process = Mock()
        popen = Mock(return_value=process)
        namespace = {'platform': SimpleNamespace(system=lambda: 'Windows'),
                     'subprocess': SimpleNamespace(Popen=popen, TimeoutExpired=subprocess.TimeoutExpired),
                     'os': __import__('os')}
        exec(compile(ast.Module(body=[start], type_ignores=[]), '<start>', 'exec'), namespace)
        handler = SimpleNamespace(executable_path='cascadeur.exe', _windows_running=lambda: False)
        namespace['start_cascadeur'](handler)
        process.wait.assert_called_once_with(timeout=10)
        process.wait.side_effect = subprocess.TimeoutExpired('cascadeur.exe', 10)
        namespace['start_cascadeur'](handler)  # A cold application stays alive.
        process.kill.assert_not_called()
        popen.reset_mock()
        handler._windows_running = lambda: True
        namespace['start_cascadeur'](handler)
        popen.assert_not_called()


if __name__ == '__main__':
    unittest.main()
