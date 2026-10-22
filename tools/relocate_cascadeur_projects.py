"""Rebind copied scene metadata to this computer without touching .casc animation.

python tools/relocate_cascadeur_projects.py --blend "D:/Film/Simple Blender.blend"
Add --apply after reviewing the dry-run report. Keep the complete sibling folder.
"""
import argparse
import importlib.util
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import time

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('scene_bridge_storage', ROOT / 'blender/addons/cascadeur_scene_bridge/storage.py')
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)
PATH_FIELDS = {'source_blend', 'folder', 'working_file', 'transfer', 'baseline_file', 'model_file'}


def rebase_metadata(metadata, blend):
    blend = Path(blend).resolve()
    old_blend = metadata['source_blend']
    old = PureWindowsPath(old_blend) if '\\' in old_blend or (len(old_blend) > 1 and old_blend[1] == ':') else PurePosixPath(old_blend)
    if old.name != blend.name:
        raise ValueError('Keep the original Blender filename when moving the project: ' + old.name)
    folder, working = storage.scene_paths(str(blend), metadata['scene_name'])
    def visit(value):
        if isinstance(value, list):
            return [visit(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {}
        for key, item in value.items():
            if key in PATH_FIELDS and isinstance(item, str):
                try:
                    relative = type(old)(item).relative_to(old.parent)
                except ValueError:
                    raise ValueError('Managed path is outside the copied project folder: ' + item)
                result[key] = str(blend.parent.joinpath(*relative.parts))
            else:
                result[key] = visit(item)
        return result
    result = visit(metadata)
    if Path(result['folder']) != folder or Path(result['working_file']) != working:
        raise ValueError('The copied folder does not match its scene identity.')
    return result


def relocate(blend, apply=False):
    blend = Path(blend).resolve()
    if not blend.is_file():
        raise FileNotFoundError(blend)
    root = blend.parent / (blend.stem + ' - Cascadeur')
    files = sorted(root.glob('*/scene.json'))
    if not files:
        raise FileNotFoundError('No scene.json files in ' + str(root))
    prepared = []
    # Validate every shot before writing the first metadata file.
    for path in files:
        original = json.loads(path.read_text())
        if original.get('pending'):
            raise ValueError('Incomplete previous export: ' + str(path))
        updated = rebase_metadata(original, blend)
        if Path(updated['folder']) != path.parent:
            raise ValueError('Unexpected shot directory: ' + str(path))
        required = [Path(updated['working_file']), Path(updated['baseline_file']),
                    Path(updated['transfer']) / 'source.npz']
        for item in required:
            if not item.is_file():
                raise FileNotFoundError('Copy the complete Cascadeur folder; missing ' + str(item))
        prepared.append((path, original, updated))
    report = []
    for path, original, updated in prepared:
        changed = original != updated
        backup = None
        if apply and changed:
            backup_dir = path.parent / 'Backups'; backup_dir.mkdir(exist_ok=True)
            backup = backup_dir / ('scene-before-relocation-' + str(time.time_ns()) + '.json')
            shutil.copy2(path, backup)
            temporary = path.with_suffix('.json.tmp')
            temporary.write_text(json.dumps(updated, indent=2)); temporary.replace(path)
        report.append({'scene': updated['scene_name'], 'changed': changed, 'applied': apply and changed,
                       'working_file': updated['working_file'], 'backup': str(backup) if backup else None})
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blend', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    print(json.dumps(relocate(args.blend, args.apply), indent=2))
