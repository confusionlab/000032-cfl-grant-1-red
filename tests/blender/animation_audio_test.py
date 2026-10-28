"""Frame math and actual MP3 encoding regression; run with Blender's Python."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

repo = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('roundtrip_audio', repo/'blender/addons/animation_roundtrip/audio.py')
audio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audio)


class AudioTimingTests(unittest.TestCase):
    def test_trimmed_opening_and_inclusive_export_range(self):
        mapping = audio.placement({'frame_start': 7, 'visible_start': 52, 'visible_end': 487}, 0, 1352, 12, 12)
        self.assertEqual((mapping['source_start'], mapping['source_end_exclusive']), (45, 480))
        self.assertEqual(mapping['native_start_frame'], 45)
        self.assertAlmostEqual(mapping['music_start_seconds'], 52/12)
        self.assertAlmostEqual(mapping['music_end_seconds'], 487/12)
        self.assertEqual(mapping['duration_seconds'], 36.25)
        shorter = audio.placement({'frame_start': 7, 'visible_start': 52, 'visible_end': 487}, 0, 100, 12, 12)
        self.assertEqual(shorter['source_end_exclusive'], 101)

    def test_edit_clock_owns_music_and_native_rate(self):
        mapping = audio.placement({'frame_start': 1117, 'visible_start': 1117, 'visible_end': 3297}, 1, 2180, 30, 12)
        self.assertEqual(mapping['native_start_frame'], 0)
        self.assertEqual(mapping['native_fps'], 12)
        self.assertEqual(mapping['tempo'], 1)
        self.assertAlmostEqual(mapping['duration_seconds'], 2180/12)
        source = audio.placement({'frame_start': 1117, 'visible_start': 1117, 'visible_end': 3297}, 1, 2180, 30, 12, 'scene')
        self.assertEqual(source['tempo'], 2.5)

    def test_unsupported_mapping_is_rejected(self):
        for change in ({'reverse': True}, {'retiming': 2}):
            with self.assertRaisesRegex(ValueError, 'retimed'):
                audio.placement(dict(frame_start=0, visible_start=0, visible_end=30, **change), 0, 29, 30, 30)
        self.assertIsNone(audio.placement({'frame_start': 0, 'visible_start': 100, 'visible_end': 200}, 0, 29, 30, 30))
        with self.assertRaisesRegex(ValueError, 'before'):
            audio.placement({'frame_start': -5, 'visible_start': -5, 'visible_end': 20}, 0, 29, 30, 30)


if __name__ == '__main__':
    unittest.main()
