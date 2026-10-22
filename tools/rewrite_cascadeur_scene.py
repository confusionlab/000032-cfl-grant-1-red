"""Replace only the native scene entry, preserving opaque tool ZIP payloads."""
import copy
from pathlib import Path
import struct
import sys
import zipfile


def rewrite_scene(source, output, scene_json):
    assert Path(source).resolve() != Path(output).resolve(), 'Keep the original project'
    with zipfile.ZipFile(source) as original, open(source, 'rb') as raw, zipfile.ZipFile(output, 'w') as result:
        for entry in original.infolist():
            if entry.filename == 'scene/scene.json':
                result.writestr(entry.filename, Path(scene_json).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
                continue
            raw.seek(entry.header_offset)
            header = raw.read(30)
            if header[:4] != b'PK\x03\x04':
                raise ValueError('Invalid Cascadeur archive')
            name_size, extra_size = struct.unpack_from('<HH', header, 26)
            raw.seek(name_size+extra_size, 1)
            cloned = copy.copy(entry)
            cloned.flag_bits &= ~8
            cloned.header_offset = result.fp.tell()
            result.fp.write(cloned.FileHeader(False))
            remaining = entry.compress_size
            while remaining:
                chunk = raw.read(min(remaining, 1024*1024))
                if not chunk:
                    raise ValueError('Truncated Cascadeur archive')
                result.fp.write(chunk)
                remaining -= len(chunk)
            result.filelist.append(cloned)
            result.NameToInfo[cloned.filename] = cloned
            result.start_dir = result.fp.tell()
            result._didModify = True


if __name__ == '__main__':
    rewrite_scene(*sys.argv[1:])
