import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from camera_marks import build_segments, constant_steps


class CameraMarks(unittest.TestCase):
    def test_cut_is_at_right_key_of_constant_interval(self):
        points = [{'frame': 1, 'value': 0, 'interpolation': 'CONSTANT'},
                  {'frame': 20, 'value': 4, 'interpolation': 'BEZIER'},
                  {'frame': 30, 'value': 7, 'interpolation': 'CONSTANT'},
                  {'frame': 40, 'value': 7, 'interpolation': 'CONSTANT'}]
        self.assertEqual([s['frame'] for s in constant_steps(points)], [20])

    def test_anchor_survives_retime_and_inserting_an_earlier_different_key(self):
        points = [{'frame': 1, 'value': 0, 'interpolation': 'CONSTANT'},
                  {'frame': 20, 'value': 4, 'interpolation': 'CONSTANT'}]
        key = constant_steps(points)[0]['keyToken']
        points[1]['frame'] = 25
        points.insert(1, {'frame': 10, 'value': 2, 'interpolation': 'CONSTANT'})
        self.assertEqual(constant_steps(points)[-1]['keyToken'], key)

    def test_merge_axes_marker_and_ignore_inactive_camera(self):
        markers = [{'frame': 1, 'camera': 'A', 'anchorId': 'initial'}, {'frame': 10, 'camera': 'B', 'anchorId': 'switch'}]
        jumps = [{'frame': 10, 'camera': 'B', 'anchorId': 'x'},
                 {'frame': 10, 'camera': 'B', 'anchorId': 'y'},
                 {'frame': 15, 'camera': 'A', 'anchorId': 'inactive'},
                 {'frame': 20.25, 'camera': 'B', 'anchorId': 'lens'}]
        segments = build_segments('Scene', 1, 30, 'A', markers, jumps)
        self.assertEqual([s['frameRange'] for s in segments], [[1, 9], [10, 20], [21, 30]])
        self.assertEqual(len(segments[1]['anchors']), 3)
        self.assertEqual(segments[2]['anchors'][0]['frame'], 20.25)

    def test_retiming_moves_parameter_boundary_without_changing_identity(self):
        jump = {'frame': 10, 'camera': 'A', 'anchorId': 'stable-source-key'}
        before = build_segments('Scene', 1, 30, 'A', [], [jump])
        after = build_segments('Scene', 1, 30, 'A', [], [{**jump, 'frame': 15}])
        self.assertEqual(before[1]['markId'], after[1]['markId'])
        self.assertEqual(after[0]['frameRange'], [1, 14])
        self.assertEqual(after[1]['frameRange'], [15, 30])

    def test_blender_uses_first_bound_camera_before_first_marker(self):
        segments = build_segments('Scene', 1, 30, 'Unbound', [{'frame': 20, 'camera': 'Bound', 'anchorId': 'marker'}], [])
        self.assertEqual(segments[0]['camera'], 'Bound')


if __name__ == '__main__':
    unittest.main()
