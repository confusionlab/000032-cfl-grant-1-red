# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable, scene-owned paths. No bpy dependency."""
import hashlib
import json
from pathlib import Path
import re


def excluded(name):
    return bool(re.fullmatch(r'(?:\d+[_ .-]*)?(?:assets?|edit|master[_ .-]*edit)', name, re.I))


def scene_paths(blend_path, scene_name):
    if not blend_path:
        raise ValueError('Save the Blender file once before exporting scenes.')
    source = Path(blend_path)
    slug = re.sub(r'[^\w .-]', '_', scene_name).strip(' .')[:80] or 'Scene'
    identity = hashlib.sha256(scene_name.encode()).hexdigest()[:8]
    folder = source.parent / (source.stem + ' - Cascadeur') / (slug + '-' + identity)
    return folder, folder / (slug + '.casc')


def read_metadata(folder):
    path = Path(folder) / 'scene.json'
    return json.loads(path.read_text()) if path.is_file() else None


def write_metadata(folder, data):
    path = Path(folder) / 'scene.json'
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(data, indent=2))
    temporary.replace(path)


def prefix(name):
    return 'CB' + hashlib.sha256(name.encode()).hexdigest()[:8] + '__'


def bone_name(tag, name):
    # Cascadeur interprets ':' as a namespace and strips it during quick rigging.
    return tag + name.replace(':', '_')
