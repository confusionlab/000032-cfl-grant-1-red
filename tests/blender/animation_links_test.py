"""Read-only link classification shared by the sidebar and Send."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest

root = Path(__file__).resolve().parents[2]
def module(name):
    spec = importlib.util.spec_from_file_location(name, root/f'blender/addons/animation_roundtrip/{name}.py')
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

links, common = module('links'), module('common')
POLICY = 'blender-keys-v1'


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='roundtrip-links-')
        self.root = Path(self.temporary.name).resolve()
        self.home = self.root/'link'

    def tearDown(self):
        assert self.root.is_relative_to(Path(tempfile.gettempdir()).resolve())
        assert self.root.name.startswith('roundtrip-links-')
        self.temporary.cleanup()

    def fixture(self, **changes):
        self.home.mkdir()
        revision = self.home/'v-first'
        revision.mkdir()
        (revision/'Animation.casc').write_bytes(b'artist native edits')
        (revision/'snapshot.blend').write_bytes(b'source backup')
        current = dict(revision=str(revision), source_signature='pose', signature_version='pose-v1',
                       export_signature='blocking', applied_export_signature='returned', keyframe_policy=POLICY)
        current.update(changes)
        (self.home/'current.json').write_text(json.dumps(current))
        return revision

    def plan(self, signature='blocking'):
        return links.send_plan(links.inspect(self.home), signature, POLICY)

    def test_inspection_does_not_create_transfer_folders(self):
        self.assertEqual(self.plan()['reason'], 'first')
        self.assertFalse(self.home.exists())

    def test_matching_blocking_or_returned_action_opens_without_writing(self):
        self.fixture()
        before = {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        for signature in ('blocking', 'returned'):
            self.assertEqual(self.plan(signature)['action'], 'open')
        self.assertEqual(before, {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()})

    def test_changed_blocking_and_older_key_policy_keep_the_previous_file(self):
        revision = self.fixture()
        self.assertEqual(self.plan('new edit')['reason'], 'changed')
        current = links.inspect(self.home)['current']
        current.pop('keyframe_policy')
        (self.home/'current.json').write_text(json.dumps(current))
        self.assertEqual(self.plan()['reason'], 'upgrade')
        self.assertEqual((revision/'Animation.casc').read_bytes(), b'artist native edits')

    def test_missing_native_can_create_a_new_revision_but_missing_backup_blocks_reuse(self):
        revision = self.fixture()
        (revision/'snapshot.blend').unlink()
        self.assertEqual(self.plan()['action'], 'blocked')
        self.assertEqual(self.plan('edited')['reason'], 'changed')
        (revision/'Animation.casc').unlink()
        self.assertEqual(self.plan()['reason'], 'missing')

    def test_legacy_signatures_and_corrupt_receipts(self):
        self.fixture(signature_version=None, source_signature='legacy', applied_signature='legacy return')
        self.assertEqual(self.plan('legacy return')['action'], 'open')
        (self.home/'current.json').write_text('{broken')
        with self.assertRaisesRegex(ValueError, 'unreadable'):
            self.plan()

    def test_links_distinguish_red_black_pair_scene_and_blender_file(self):
        red, black, scene = NS(name='Red'), NS(name='Black'), NS(name='Shot')
        source = str(self.root/'source.blend')
        folders = [common.group_folder(source, scene, rigs) for rigs in ([red], [black], [red, black])]
        self.assertEqual(len(set(folders)), 3)
        self.assertEqual(folders[-1], common.group_folder(source, scene, [black, red]))
        self.assertNotEqual(folders[-1], common.group_folder(source, NS(name='Other'), [red, black]))
        self.assertNotEqual(folders[-1], common.group_folder(str(self.root/'copy.blend'), scene, [red, black]))


if __name__ == '__main__':
    unittest.main()
