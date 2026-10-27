"""Verify transferred public binaries and model weights before using them in WSL."""
import hashlib
import json
from pathlib import Path
import sys

root, manifest = Path(sys.argv[1]).resolve(), json.loads(Path(sys.argv[2]).read_text())
for entry in manifest['downloads']:
    path = (root/entry['path']).resolve()
    if not path.is_relative_to(root): raise ValueError('Invalid staging path')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''): digest.update(block)
    if digest.hexdigest() != entry['sha256'] or ('bytes' in entry and path.stat().st_size != entry['bytes']):
        raise ValueError(f'Invalid staged file: {entry["path"]}')
    print('SHA256 OK', entry['path'], flush=True)
