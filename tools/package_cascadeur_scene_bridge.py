"""Build both installable add-on ZIPs, including dependencies and licenses."""
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
for name in ('cascadeur_bridge', 'cascadeur_scene_bridge'):
    source = root / 'blender' / 'addons' / name
    output = root / 'artifacts' / 'cascadeur-scene-bridge' / (name + '.zip')
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                archive.write(path, str(Path(name) / path.relative_to(source)))
        if name == 'cascadeur_scene_bridge':
            archive.write(root / 'docs' / 'cascadeur-scene-bridge.md', name + '/README.md')
    print(output)
