import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from paint_import import exclude_floor_objects, is_floor_object


class PaintImportTests(unittest.TestCase):
    def test_only_named_floor_meshes_are_excluded(self):
        for name in ['Ground', 'Floor.001', 'SH020_Movement.Ground.Control.Ground', 'Scene.Floor']:
            self.assertTrue(is_floor_object(SimpleNamespace(name=name, type='MESH')))
        for name in ['Background', 'Crowd.Control.Crowd.Scatter', 'Crowd.GroundShadow', 'Red.Body', 'Ground.Control']:
            self.assertFalse(is_floor_object(SimpleNamespace(name=name, type='MESH')))
        self.assertFalse(is_floor_object(SimpleNamespace(name='Ground', type='EMPTY')))

    def test_filter_preserves_dependencies_and_other_visibility(self):
        mesh=object()
        floor=SimpleNamespace(name='Ground', type='MESH', hide_render=False, hide_viewport=False, data=mesh)
        crowd=SimpleNamespace(name='Crowd', type='MESH', hide_render=False, ground=floor)
        hidden=SimpleNamespace(name='Hidden.Body', type='MESH', hide_render=True)
        objects=[floor, crowd, hidden]
        bpy=SimpleNamespace(data=SimpleNamespace(objects=objects))
        self.assertEqual(exclude_floor_objects(bpy), ['Ground'])
        self.assertTrue(floor.hide_render)
        self.assertFalse(floor.hide_viewport)
        self.assertIs(crowd.ground, floor)
        self.assertIs(floor.data, mesh)
        self.assertFalse(crowd.hide_render)
        self.assertTrue(hidden.hide_render)
        self.assertEqual(exclude_floor_objects(bpy), ['Ground'])


if __name__ == '__main__':
    unittest.main()
