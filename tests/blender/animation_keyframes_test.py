"""Source key timing, boundaries and interpolation; no Blender scene required."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

spec = importlib.util.spec_from_file_location('source_keys', Path(__file__).resolve().parents[2]/'blender/addons/animation_roundtrip/keyframes.py')
keys = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keys)


def curve(frames, mode='BEZIER', extrapolation='CONSTANT'):
    return NS(keyframe_points=[NS(co=NS(x=f), interpolation=mode) for f in frames], extrapolation=extrapolation)


class SourceKeyTests(unittest.TestCase):
    def test_only_authored_times_and_clip_boundaries(self):
        actual = keys.curve_plan([curve([2, 8, 17]), curve([8, 12])], 5, 20)
        self.assertEqual(actual['source_frames'], [8, 12, 17])
        self.assertEqual(actual['frames'], [0, 3, 7, 12, 15])
        self.assertEqual(actual['boundary_frames'], [5, 20])
        self.assertEqual(actual['interpolation']['12'], 'STEP')

    def test_step_linear_and_static(self):
        self.assertEqual(keys.curve_plan([curve([1, 20], 'CONSTANT')], 1, 20)['interpolation'], {'0': 'STEP'})
        self.assertEqual(keys.curve_plan([curve([1, 20], 'LINEAR')], 1, 20)['interpolation'], {'0': 'LINEAR'})
        self.assertEqual(keys.curve_plan([], 7, 7)['frames'], [0])
        self.assertEqual(keys.curve_plan([], 7, 17)['interpolation'], {'0': 'STEP'})

    def test_subframes_are_not_silently_rounded(self):
        with self.assertRaisesRegex(ValueError, 'subframe'):
            keys.curve_plan([curve([1, 2.5, 10])], 1, 10)


if __name__ == '__main__':
    unittest.main()
