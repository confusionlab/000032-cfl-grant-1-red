"""Install the repo's two add-ons from a background Blender process.

blender --background --python tools/install_cascadeur_bridge.py -- --cascadeur PATH
Never pass a production blend file or --factory-startup to this command.
"""
import argparse
import configparser
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
MODULES = ('cascadeur_bridge', 'cascadeur_scene_bridge')


def installation_paths(cascadeur):
    path = Path(cascadeur).expanduser().resolve()
    executable = path / 'Contents/MacOS/cascadeur' if path.suffix.lower() == '.app' else path
    resources = path / 'Contents/Resources/resources' if path.suffix.lower() == '.app' else path.parent / 'resources'
    if not executable.is_file():
        raise FileNotFoundError('Cascadeur executable not found: ' + str(executable))
    commands = resources / 'scripts/python/commands/externals'
    if not commands.parent.is_dir() or not (resources / 'autorig_templates/Mixamo_Namespace_Template_New.qrigcasc').is_file():
        raise FileNotFoundError('Cascadeur Python commands / Mixamo templates not found beside ' + str(executable))
    return path, commands


def set_port(path, port):
    config = configparser.ConfigParser()
    config.read(path)
    if not config.has_section('Addon Settings'):
        config.add_section('Addon Settings')
    config.set('Addon Settings', 'port', str(port))
    with path.open('w') as output:
        config.write(output)


def install(cascadeur, port=None):
    import bpy
    import addon_utils
    if not bpy.app.background:
        raise RuntimeError('Save and close Blender, then run this installer in background mode.')
    configured_path, commands = installation_paths(cascadeur)
    addons = Path(bpy.utils.user_resource('SCRIPTS', path='addons', create=True))
    if port is None:
        config = configparser.ConfigParser()
        config.read(addons / 'cascadeur_bridge/settings.cfg')
        port = config.getint('Addon Settings', 'port', fallback=53145)
    if not 1024 <= port <= 65535:
        raise ValueError('Choose a TCP port from 1024 through 65535.')
    # Fail before replacing add-ons if the Cascadeur install is not writable.
    commands.mkdir(exist_ok=True)
    probe = commands / ('.scene-bridge-write-test-' + str(time.time_ns()))
    probe.write_text(''); probe.unlink()
    backup = Path(bpy.utils.user_resource('CONFIG')) / 'cascadeur-install-backups' / str(time.time_ns())
    backup.mkdir(parents=True)
    preferences = backup.parent.parent / 'userpref.blend'
    if preferences.is_file():
        shutil.copy2(preferences, backup / preferences.name)
    for name in MODULES:
        previous = addons / name
        if previous.exists():
            shutil.copytree(previous, backup / name, ignore=shutil.ignore_patterns('__pycache__'))
        if name in bpy.context.preferences.addons:
            addon_utils.disable(name, default_set=True)
    for key in list(sys.modules):
        if any(key == name or key.startswith(name + '.') for name in MODULES):
            del sys.modules[key]
    for name in MODULES:
        shutil.copytree(ROOT / 'blender/addons' / name, addons / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    set_port(addons / 'cascadeur_bridge/settings.cfg', port)
    bundled = addons / 'cascadeur_bridge/csc_files/externals'
    set_port(bundled / 'settings.cfg', port)
    sources = list(bundled.iterdir()) + [addons / 'cascadeur_scene_bridge/cascadeur_scene.py']
    for source in sources:
        if not source.is_file():
            continue
        destination = commands / source.name
        if destination.exists():
            if source.name == '__init__.py':
                continue  # Preserve the app's existing external-command package.
            (backup / 'native').mkdir(exist_ok=True)
            shutil.copy2(destination, backup / 'native' / source.name)
        shutil.copy2(source, destination)
    bpy.utils.refresh_script_paths()
    if str(addons) not in sys.path:
        sys.path.insert(0, str(addons))
    for name in MODULES:
        module = addon_utils.enable(name, default_set=True, persistent=True)
        if module is None or name not in bpy.context.preferences.addons:
            raise RuntimeError('Could not enable ' + name + '; backups are in ' + str(backup))
    bpy.context.preferences.addons['cascadeur_bridge'].preferences.csc_exe_path = str(configured_path)
    from cascadeur_bridge.utils.csc_handling import CascadeurHandler
    assert CascadeurHandler().is_csc_exe_path_valid
    assert Path(CascadeurHandler().commands_path) / 'externals' == commands
    import cascadeur_scene_bridge
    assert cascadeur_scene_bridge.CSB_OT_transfer.is_registered
    bpy.ops.wm.save_userpref()
    result = {'installed': list(MODULES), 'version': list(cascadeur_scene_bridge.bl_info['version']),
              'cascadeur': str(configured_path), 'commands': str(commands), 'port': port,
              'backup': str(backup), 'scene_files_changed': False}
    (backup / 'installation.json').write_text(json.dumps(result, indent=2))
    print('CASCADEUR_INSTALL_OK ' + json.dumps(result))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cascadeur', required=True)
    parser.add_argument('--port', type=int)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    install(args.cascadeur, args.port)
