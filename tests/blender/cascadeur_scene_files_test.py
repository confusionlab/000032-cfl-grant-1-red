"""Ordinary Python tests for portable paths and opaque native ZIP payloads."""
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    path = ROOT / 'blender/addons/cascadeur_scene_bridge' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.modules.setdefault('csc', types.ModuleType('csc'))
storage = load('storage')
command = load('cascadeur_scene')


class SceneFilesTest(unittest.TestCase):
    def test_exclusions_and_paths(self):
        for name in ('00_EDIT', '01_ASSETS', 'Assets', 'asset', 'Master Edit'):
            self.assertTrue(storage.excluded(name))
        self.assertFalse(storage.excluded('SH010_Opening'))
        folder, project = storage.scene_paths('/work/Film.blend', '../../Shot:01')
        self.assertEqual(folder.parent, Path('/work/Film - Cascadeur'))
        self.assertEqual(project.parent, folder)
        self.assertEqual(project.suffix, '.casc')
        self.assertEqual(storage.scene_paths('/work/Film.blend', '../../Shot:01'), (folder, project))
        with self.assertRaises(ValueError):
            storage.scene_paths('', 'Shot')

    def test_native_payload_is_preserved_without_decompression(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'empty.casc'
            target = Path(directory) / 'prepared.casc'
            with zipfile.ZipFile(source, 'w', zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('scene/scene.json', b'native scene payload' * 100)
                archive.writestr('scene/scene_settings.json', '{"Data":{"FPS":30}}')
            command._seed_settings(source, target, 12)
            with zipfile.ZipFile(source) as a, zipfile.ZipFile(target) as b:
                self.assertEqual(a.read('scene/scene.json'), b.read('scene/scene.json'))
                self.assertEqual(json.loads(b.read('scene/scene_settings.json'))['Data']['FPS'], 12)
                self.assertEqual(b.testzip(), None)
            # Mark the unchanged opaque entry as method 93 in both ZIP headers.
            # zipfile cannot decode it, which must not prevent a raw copy.
            data = bytearray(source.read_bytes())
            with zipfile.ZipFile(source) as archive:
                offset = archive.getinfo('scene/scene.json').header_offset
                struct.pack_into('<H', data, offset + 8, 93)
            central = data.index(b'PK\x01\x02')
            struct.pack_into('<H', data, central + 10, 93)
            source.write_bytes(data)
            command._seed_settings(source, target, 23.976)
            with zipfile.ZipFile(target) as archive:
                self.assertEqual(archive.getinfo('scene/scene.json').compress_type, 93)
                self.assertEqual(json.loads(archive.read('scene/scene_settings.json'))['Data']['FPS'], 23.976)


if __name__ == '__main__':
    unittest.main()
