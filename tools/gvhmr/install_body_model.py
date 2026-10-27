"""Install the user's official SMPL-X NPZ/ZIP, retaining original bytes and hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile
import numpy as np


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''): value.update(block)
    return value.hexdigest()


def install(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file() or source.suffix.lower() not in ('.zip', '.npz'):
        raise ValueError('Choose the official downloaded SMPL-X ZIP or SMPLX_NEUTRAL.npz')
    destination.mkdir(parents=True, exist_ok=True)
    source_hash = digest(source)
    originals = destination/'originals'
    originals.mkdir(exist_ok=True)
    original = originals/f'{source_hash[:16]}-{source.name}'
    if original.exists():
        if digest(original) != source_hash: raise ValueError('A retained original differs; preserving it and stopping')
    else:
        shutil.copy2(source, original)
        if digest(original) != source_hash: raise ValueError('Original copy checksum mismatch')
    with tempfile.TemporaryDirectory(dir=destination) as work:
        candidate = Path(work)/'SMPLX_NEUTRAL.npz'
        if source.suffix.lower() == '.zip':
            with ZipFile(original) as archive:
                members = [m for m in archive.infolist() if m.filename.replace('\\', '/').split('/')[-1] == candidate.name]
                if len(members) != 1: raise ValueError('The ZIP must contain exactly one SMPLX_NEUTRAL.npz')
                member = members[0]
                if not 0 < member.file_size <= 2_000_000_000: raise ValueError('Unexpected body-model size')
                with archive.open(member) as stream, candidate.open('wb') as output:
                    shutil.copyfileobj(stream, output, 4*1024*1024)
        else: shutil.copy2(original, candidate)
        with np.load(candidate, allow_pickle=False) as model:
            template, parents = model['v_template'], model['kintree_table']
            if template.shape != (10475, 3) or parents.shape != (2, 55) or not np.isfinite(template).all():
                raise ValueError('Expected a standard 55-joint SMPL-X neutral model')
            if model['J_regressor'].shape != (55, 10475) or model['shapedirs'].shape[:2] != (10475, 3):
                raise ValueError('Invalid SMPL-X shape/regressor data')
        target = destination/'smplx'/candidate.name
        target.parent.mkdir(exist_ok=True)
        candidate_hash = digest(candidate)
        if target.exists():
            if digest(target) != candidate_hash: raise ValueError('Existing model differs; preserving it and stopping')
        else: candidate.rename(target)
        receipt = {'source': source.name, 'sourceSha256': source_hash,
                   'sourceUrl': 'https://smpl-x.is.tue.mpg.de/download.php',
                   'licenseUrl': 'https://smpl-x.is.tue.mpg.de/modellicense.html',
                   'retainedOriginal': original.relative_to(destination).as_posix(),
                   'model': 'smplx/SMPLX_NEUTRAL.npz', 'modelBytes': target.stat().st_size,
                   'modelSha256': candidate_hash}
        (destination/f'install-{source_hash[:16]}.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        print(json.dumps(receipt, indent=2), flush=True)
        return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--destination')
    args = parser.parse_args()
    if args.destination is None:
        from gvhmr.utils.assets import BODY_MODEL_ROOT
        args.destination = str(BODY_MODEL_ROOT)
    install(args.source, args.destination)
