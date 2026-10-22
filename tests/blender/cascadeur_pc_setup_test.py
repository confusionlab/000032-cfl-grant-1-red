"""Portable installer and copied-project metadata checks; no Blender required."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'tools' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


installer = load('install_cascadeur_bridge')
relocation = load('relocate_cascadeur_projects')


class PcSetupTest(unittest.TestCase):
    def test_installation_requires_executable_and_templates(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            executable = root / 'cascadeur.exe'; executable.touch()
            with self.assertRaises(FileNotFoundError):
                installer.installation_paths(executable)
            (root / 'resources/scripts/python/commands').mkdir(parents=True)
            (root / 'resources/autorig_templates').mkdir()
            (root / 'resources/autorig_templates/Mixamo_Namespace_Template_New.qrigcasc').touch()
            _, commands = installer.installation_paths(executable)
            self.assertEqual(commands, root / 'resources/scripts/python/commands/externals')

    def test_relocation_preserves_animation_and_backs_up_metadata(self):
        for original in ['/Users/artist/Film/Simple Blender.blend', r'C:\Users\Artist\Film\Simple Blender.blend']:
            with self.subTest(original=original), tempfile.TemporaryDirectory() as temporary:
                blend = Path(temporary).resolve() / 'Simple Blender.blend'; blend.touch()
                folder, project = relocation.storage.scene_paths(str(blend), 'SH030_Exit')
                transfer = folder / 'Transfers/revision'; transfer.mkdir(parents=True)
                project.write_bytes(b'artist animation must stay identical')
                (transfer / 'baseline.fbx').touch(); (transfer / 'source.npz').touch()
                old = original.rsplit('\\', 1)[0] if '\\' in original else original.rsplit('/', 1)[0]
                old_folder = old + '/Simple Blender - Cascadeur/' + folder.name
                metadata = dict(source_blend=original, scene_name='SH030_Exit', folder=old_folder,
                                working_file=old_folder + '/' + project.name, transfer=old_folder + '/Transfers/revision',
                                baseline_file=old_folder + '/Transfers/revision/baseline.fbx', pending=False,
                                characters=[{'name': 'Red', 'prefix': 'CB0123__'}])
                path = folder / 'scene.json'; path.write_text(json.dumps(metadata))
                before = path.read_bytes()
                self.assertTrue(relocation.relocate(blend)[0]['changed'])
                self.assertEqual(path.read_bytes(), before)
                report = relocation.relocate(blend, apply=True)
                self.assertEqual(Path(report[0]['backup']).read_bytes(), before)
                self.assertEqual(project.read_bytes(), b'artist animation must stay identical')
                updated = json.loads(path.read_text())
                self.assertEqual(updated['source_blend'], str(blend))
                self.assertEqual(updated['characters'], metadata['characters'])
                self.assertFalse(relocation.relocate(blend, apply=True)[0]['changed'])
                (transfer / 'source.npz').unlink()
                with self.assertRaises(FileNotFoundError):
                    relocation.relocate(blend, apply=True)


if __name__ == '__main__':
    unittest.main()
