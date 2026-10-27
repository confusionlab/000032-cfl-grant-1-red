"""Fetch a small, paired DD100 selection; keep byte-preserved originals private."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import pickle
from urllib.request import Request, urlopen
from zipfile import ZipFile
import numpy as np

SOURCE = 'https://lisiyao21.github.io/projects/Duolando/'
RAW_ID = '1sWc1MeRhRa9LoxarsJVFvt5vxsRk-F_M'
PROCESSED_ID = '1MpoytmnSGbiVLSOL0QKvGz4dmW_8TrH6'
PROCESSED_SIZE = 5122761922
SAMPLES = [
    ('Ballet_001_001', 'Ballet duet I', 'Ballet', 'Supported balances, soft arm lines and unhurried turns.'),
    ('Ballet_002_001', 'Ballet duet II', 'Ballet', 'More open space between the dancers, with reaching gestures and shared turns.'),
    ('Waltz_001_004', 'Waltz duet', 'Waltz', 'A flowing ballroom option with a continuous shared rhythm.'),
]


class RangeFile(io.RawIOBase):
    """Seek a public ZIP through bounded, strictly checked HTTP byte ranges."""
    def __init__(self, url, size):
        self.url, self.size, self.pos, self.downloaded = url, size, 0, 0
        self.cache = {}

    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self, offset, whence=0):
        self.pos = offset if whence == 0 else self.pos+offset if whence == 1 else self.size+offset
        if not 0 <= self.pos <= self.size: raise ValueError('Invalid archive seek')
        return self.pos

    def read(self, size=-1):
        size = min(self.size-self.pos, size if size >= 0 else self.size-self.pos)
        if size <= 0: return b''
        if size > 16_000_000: raise ValueError('Refusing oversized archive range')
        start, end = self.pos, self.pos+size-1
        key = (start, end)
        if key not in self.cache:
            with urlopen(Request(self.url, headers={'Range': f'bytes={start}-{end}'}), timeout=45) as response:
                if response.status != 206 or response.headers.get('Content-Range') != f'bytes {start}-{end}/{self.size}':
                    raise ValueError('The server did not honor the exact archive range')
                data = response.read(size+1)
                if len(data) != size: raise ValueError('Incomplete archive range')
                self.cache[key] = data
                self.downloaded += size
        self.pos += size
        return self.cache[key]


class NumpyOnlyUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        import numpy._core.multiarray as multiarray
        allowed = {('numpy', 'ndarray'): np.ndarray, ('numpy', 'dtype'): np.dtype}
        for prefix in ('numpy.core.multiarray', 'numpy._core.multiarray'):
            allowed[prefix, '_reconstruct'] = multiarray._reconstruct
            allowed[prefix, 'scalar'] = multiarray.scalar
        if (module, name) not in allowed:
            raise ValueError(f'Unexpected object in source array: {module}.{name}')
        return allowed[module, name]


def read_smplx(data):
    stream = io.BytesIO(data)
    version = np.lib.format.read_magic(stream)
    header = np.lib.format.read_array_header_1_0 if version == (1, 0) else np.lib.format.read_array_header_2_0
    shape, _, dtype = header(stream)
    if shape != () or not dtype.hasobject: raise ValueError('Unexpected SMPL-X container')
    value = NumpyOnlyUnpickler(stream).load().item()
    for key in ('poses', 'transl', 'global_orient', 'betas'):
        if not isinstance(value.get(key), np.ndarray) or not np.isfinite(value[key]).all():
            raise ValueError(f'Invalid source field: {key}')
    return value


def retain(path, content):
    if path.exists():
        if path.read_bytes() != content: raise ValueError(f'Refusing to replace {path}')
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return {'filename': path.name, 'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()}


def download(raw_archive, processed_url, output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    remote = RangeFile(processed_url, PROCESSED_SIZE)
    catalog = {'schema': 'motion-library-duets-1', 'source': 'DD100', 'sourceUrl': SOURCE,
               'licenseUrl': 'https://github.com/lisiyao21/Bailando/blob/main/LICENSE',
               'archiveIds': {'raw': RAW_ID, 'processed': PROCESSED_ID}, 'samples': []}
    with ZipFile(raw_archive) as original, ZipFile(remote) as processed:
        for clip_id, title, style, reason in SAMPLES:
            folder = output/'originals'/clip_id
            entry = {'id': clip_id, 'title': title, 'style': style, 'reviewReason': reason,
                     'fps': 30, 'actors': [], 'source': 'DD100', 'sourceUrl': SOURCE}
            for role in ('00', '01'):
                filename = f'{clip_id}_{role}.npy'
                raw = original.read('data/motion/smplx/all/'+filename)
                smplx = read_smplx(raw)
                pos_member = 'data/motion/pos3d/all/'+filename
                rot_member = next(name for name in processed.namelist()
                                  if name.startswith('data/motion/rotmat/') and name.endswith('/'+filename))
                positions_raw, rotations_raw = processed.read(pos_member), processed.read(rot_member)
                positions = np.load(io.BytesIO(positions_raw), allow_pickle=False).reshape(-1, 55, 3)
                rotations = np.load(io.BytesIO(rotations_raw), allow_pickle=False)
                frames = len(smplx['poses'])
                if positions.shape != (frames, 55, 3) or rotations.shape != (frames, 498):
                    raise ValueError('Raw and preprocessed frame counts differ')
                if not np.isfinite(positions).all() or not np.isfinite(rotations).all():
                    raise ValueError('Nonfinite processed data')
                if not np.allclose(rotations[:, :3], smplx['transl'], atol=1e-6):
                    raise ValueError('Processed data does not match the original take')
                if 'frames' in entry and entry['frames'] != frames: raise ValueError('Pair is not synchronized')
                entry['frames'] = frames
                files = {}
                for kind, content in [('smplx', raw), ('pos3d', positions_raw), ('rotmat', rotations_raw)]:
                    dest = folder/kind/filename
                    files[kind] = dict(retain(dest, content), path=dest.relative_to(output).as_posix())
                entry['actors'].append({'id': role, 'role': 'follower' if role == '00' else 'leader',
                                        'gender': smplx['meta']['gender'], 'files': files})
                print(f'Downloaded {clip_id} actor {role}: {frames} synchronized samples', flush=True)
            catalog['samples'].append(entry)
    catalog['processedBytesTransferred'] = remote.downloaded
    (output/'catalog.json').write_text(json.dumps(catalog, indent=2), encoding='utf-8')
    print(json.dumps({'pairs': len(catalog['samples']), 'processedBytesTransferred': remote.downloaded}), flush=True)
    return catalog


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--raw-archive', required=True)
    parser.add_argument('--processed-url-file', required=True, help='Private temporary URL from the official public Drive download form')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    download(args.raw_archive, Path(args.processed_url_file).read_text().strip(), args.output)
