"""License-free format/math fixtures; these are not video inference evidence."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from export_motion import convert, PARENTS, NAMES, axis_angle_matrices


def fixture(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    offsets = np.array([[0, 1, 0], [.1, -.1, 0], [-.1, -.1, 0], [0, .1, 0],
        [0, -.4, 0], [0, -.4, 0], [0, .1, 0], [0, -.4, 0], [0, -.4, 0],
        [0, .1, 0], [0, 0, .15], [0, 0, .15], [0, .15, 0], [.1, .1, 0],
        [-.1, .1, 0], [0, .18, 0], [.15, 0, 0], [-.15, 0, 0],
        [.25, 0, 0], [-.25, 0, 0], [.25, 0, 0], [-.25, 0, 0]], dtype=float)
    rest = offsets.copy()
    for joint in range(1, 22): rest[joint] += rest[PARENTS[joint]]
    model = root/'synthetic-model.npz'
    np.savez(model, v_template=rest, shapedirs=np.zeros((22, 3, 10)),
             J_regressor=np.eye(22), kintree_table=np.array([PARENTS, list(range(22))]))
    frames = 3
    pose = np.zeros((frames, 63)); pose[1:, (4-1)*3+2] = np.pi/2
    orient = np.zeros((frames, 3)); orient[2, 1] = np.pi/2
    transl = np.array([[0, 0, 0], [1, 0, 0], [2, .2, 0]])
    params = {'world_body_pose': pose, 'world_global_orient': orient,
              'world_transl': transl, 'world_betas': np.zeros((frames, 10)), 'fps': np.array(30.)}
    motion = root/'synthetic-motion.npz'
    np.savez(motion, **params)
    # Explicit quarter-turn matrices, independent of the exporter's Rodrigues math.
    local = np.tile(np.eye(3), (frames, 22, 1, 1))
    local[1:, 4] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    local[2, 0] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    global_r = np.empty_like(local)
    expected = np.empty((frames, 22, 3)); expected[:, 0] = rest[0]+transl
    for joint, parent in enumerate(PARENTS):
        global_r[:, joint] = local[:, joint] if parent < 0 else global_r[:, parent] @ local[:, joint]
        if parent >= 0: expected[:, joint] = expected[:, parent]+np.einsum('fij,j->fi', global_r[:, parent], offsets[joint])
    return motion, model, params, expected


class ConversionTests(unittest.TestCase):
    def test_root_motion_and_local_quarter_turns(self):
        with tempfile.TemporaryDirectory() as root:
            motion, model, _, expected = fixture(root)
            result = convert(motion, model, Path(root)/'exports', expected)
            self.assertLess(result['maxSourceJointErrorMeters'], 1e-12)
            np.testing.assert_allclose(expected[1, 7], [1.5, .5, 0], atol=1e-12)
            self.assertEqual(result['frames'], 3)
            with self.assertRaisesRegex(ValueError, 'Preserving'): convert(motion, model, Path(root)/'exports')

    def test_rejects_nonfinite_parameters_and_variable_shape(self):
        with tempfile.TemporaryDirectory() as root:
            motion, model, params, _ = fixture(root)
            for key, change in [('world_transl', np.nan), ('world_betas', .1)]:
                damaged = {name: value.copy() for name, value in params.items()}
                damaged[key][1, 0] = change
                np.savez(motion, **damaged)
                with self.assertRaises(ValueError): convert(motion, model, Path(root)/key)

    def test_rejects_mismatching_source_reference(self):
        with tempfile.TemporaryDirectory() as root:
            motion, model, _, expected = fixture(root)
            expected[1, 7, 0] += .01
            with self.assertRaisesRegex(ValueError, 'mismatch'): convert(motion, model, Path(root)/'exports', expected)

    def test_zero_and_tiny_axis_angle_are_stable(self):
        matrices = axis_angle_matrices(np.array([[0., 0, 0], [1e-15, 0, 0]]))
        np.testing.assert_allclose(matrices[0], np.eye(3), atol=0)
        np.testing.assert_allclose(matrices @ matrices.transpose(0, 2, 1), np.eye(3)[None].repeat(2, axis=0), atol=1e-14)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixture-output', type=Path)
    args, rest = parser.parse_known_args()
    if args.fixture_output:
        motion, model, _, expected = fixture(args.fixture_output)
        dest = args.fixture_output/'exports'
        convert(motion, model, dest, expected)
        (dest/'expected.json').write_text(json.dumps([{name: point.tolist() for name, point in zip(NAMES, frame)} for frame in expected]))
        (args.fixture_output/'README.txt').write_text('Synthetic format/math fixture only. Not a recovered video or licensed body model.\n')
    else: unittest.main(argv=['test_export_motion.py']+rest)
