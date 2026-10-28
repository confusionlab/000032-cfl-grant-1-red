# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside Blender to install the two-button companion, not the old bridge.

Uses this Blender's configured upstream 1.2.0 installation. Does not save scenes.
Restart the configured Cascadeur after installing its new native command.
"""
import importlib
from pathlib import Path
import shutil
import time

import addon_utils
import bpy


def install():
    upstream = 'bl_ext.user_default.cascadeur_bridge'
    if upstream not in bpy.context.preferences.addons:
        raise RuntimeError('Enable and configure upstream Cascadeur Bridge 1.2.0 first.')
    package = importlib.import_module(upstream)
    manifest = Path(package.__file__).with_name('blender_manifest.toml').read_text(encoding='utf-8')
    if 'version = "1.2.0"' not in manifest:
        raise RuntimeError('This companion was qualified with upstream 1.2.0; do not replace it automatically.')
    handler = importlib.import_module(upstream + '.utils.csc_handling').CascadeurHandler()
    if not handler.is_csc_bridge_installed:
        raise RuntimeError('Complete the upstream bridge Cascadeur setup first.')
    source = Path(__file__).resolve().parents[1] / 'blender/addons/animation_roundtrip'
    destination = Path(bpy.utils.user_resource('SCRIPTS', path='addons', create=True)) / 'animation_roundtrip'
    native = Path(handler.commands_path) / 'animation_roundtrip.py'
    backup = Path(bpy.utils.user_resource('CONFIG')) / 'animation-roundtrip-backups' / str(time.time_ns())
    backup.mkdir(parents=True)
    preferences = Path(bpy.utils.user_resource('CONFIG')) / 'userpref.blend'
    if preferences.exists():
        shutil.copy2(preferences, backup / preferences.name)
    if destination.exists():
        shutil.copytree(destination, backup / 'animation_roundtrip')
    if native.exists():
        shutil.copy2(native, backup / 'native.py')
    if 'animation_roundtrip' in bpy.context.preferences.addons:
        raise RuntimeError('Companion is already enabled. Disable it before updating; backup created.')
    destination.mkdir(exist_ok=True)
    for path in source.glob('*.py'):
        shutil.copy2(path, destination / path.name)
    for path in source.glob('*.mjs'):
        shutil.copy2(path, destination / path.name)
    shutil.copy2(source / 'native.py', native)
    bpy.utils.refresh_script_paths()
    addon_utils.modules_refresh()
    addon_utils.enable('animation_roundtrip', default_set=True)
    if 'animation_roundtrip' not in bpy.context.preferences.addons:
        raise RuntimeError('Companion could not be enabled.')
    bpy.ops.wm.save_userpref()
    return {'installed': str(destination), 'native': str(native), 'backup': str(backup)}


if __name__ == '__main__':
    print(install())
