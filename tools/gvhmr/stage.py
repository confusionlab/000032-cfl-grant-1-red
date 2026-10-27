"""Stage checksum-verified public installers and inference weights, no env changes."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

VERSIONS = Path(__file__).with_name('versions.json')


def verify(path, entry):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''): digest.update(block)
    size = path.stat().st_size
    if digest.hexdigest() != entry['sha256'] or ('bytes' in entry and size != entry['bytes']):
        raise ValueError(f'Checksum/size mismatch: {path}')
    return {'path': entry['path'], 'bytes': size, 'sha256': digest.hexdigest(), 'url': entry['url']}


def download(root, entry):
    dest = (root/entry['path']).resolve()
    if not dest.is_relative_to(root): raise ValueError('Download outside staging root')
    if dest.exists():
        record = verify(dest, entry)
        print('Verified retained:', entry['path'], flush=True)
        return record
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name+'.part')
    print('Downloading:', entry['path'], flush=True)
    subprocess.run(['curl.exe' if __import__('os').name == 'nt' else 'curl',
                    '--fail', '--location', '--retry', '4', '--retry-all-errors',
                    '--connect-timeout', '25', '--max-time', '7200', '--continue-at', '-',
                    '--silent', '--show-error', '--output', str(partial), entry['url']], check=True)
    record = verify(partial, entry)
    if dest.exists(): raise ValueError(f'Output appeared during download: {dest}')
    partial.rename(dest)
    print('Downloaded and SHA256 verified:', entry['path'], record['bytes'], flush=True)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, help='Private staging directory, outside Git')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = root/'.download.lock'
    handle = lock.open('x')
    try:
        versions = json.loads(VERSIONS.read_text())
        results, errors = [], []
        with ThreadPoolExecutor(max_workers=3) as pool:
            for future in as_completed([pool.submit(download, root, entry) for entry in versions['downloads']]):
                try: results.append(future.result())
                except Exception as error:
                    errors.append(str(error)); print('Pending:', error, flush=True)
                (root/'download-receipts.json').write_text(json.dumps({
                    'checkedAt': datetime.now(timezone.utc).isoformat(),
                    'gvhmrCommit': versions['commit'], 'files': results, 'errors': errors,
                }, indent=2), encoding='utf-8')
        if errors: raise RuntimeError('Some downloads remain incomplete; see private download-receipts.json')
    finally:
        handle.close()
        lock.unlink()


if __name__ == '__main__': main()
