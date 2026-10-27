"""License-free installer fixtures, never used for motion inference."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
import numpy as np
from install_body_model import install, digest


def model_bytes(offset=0):
    data = io.BytesIO()
    np.savez_compressed(data, v_template=np.full((10475, 3), offset, dtype=np.float32),
        kintree_table=np.zeros((2, 55), dtype=np.int64),
        J_regressor=np.zeros((55, 10475), dtype=np.float32),
        shapedirs=np.zeros((10475, 3, 10), dtype=np.float32))
    return data.getvalue()


class InstallerTests(unittest.TestCase):
    def test_original_retained_and_existing_different_model_preserved(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            source, target = root/'synthetic.npz', root/'installed'
            source.write_bytes(model_bytes())
            receipt = install(source, target)
            self.assertEqual(digest(source), receipt['sourceSha256'])
            self.assertEqual((target/receipt['retainedOriginal']).read_bytes(), source.read_bytes())
            install(source, target)  # Idempotent when the retained bytes agree.
            original = (target/'smplx/SMPLX_NEUTRAL.npz').read_bytes()
            source.write_bytes(model_bytes(1))
            with self.assertRaisesRegex(ValueError, 'Existing model differs'): install(source, target)
            self.assertEqual((target/'smplx/SMPLX_NEUTRAL.npz').read_bytes(), original)

    def test_ambiguous_archives_are_rejected_without_installing_a_model(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root/'ambiguous.zip'
            with ZipFile(archive, 'w') as output:
                for folder in ('first', 'second'):
                    output.writestr(folder+'/SMPLX_NEUTRAL.npz', model_bytes())
            with self.assertRaisesRegex(ValueError, 'exactly one'): install(archive, root/'installed')
            self.assertFalse((root/'installed/smplx/SMPLX_NEUTRAL.npz').exists())

    def test_unexpected_numpy_objects_are_not_unpickled(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'object.npz'
            np.savez(source, v_template=np.array({'unexpected': 'object'}))
            with self.assertRaises(ValueError): install(source, root/'installed')
            self.assertFalse((root/'installed/smplx/SMPLX_NEUTRAL.npz').exists())


if __name__ == '__main__': unittest.main()
