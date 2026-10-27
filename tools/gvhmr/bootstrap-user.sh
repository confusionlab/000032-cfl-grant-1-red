#!/usr/bin/env bash
set -euo pipefail
source_dir=${1:?workflow source directory required}
stage_dir=${2:?verified staging directory required}
test "$(id -un)" = kiha
gv_repo="$HOME/apps/gvhmr"
gv_assets="$HOME/.local/share/gvhmr"
gv_workflow="$HOME/.local/lib/gvhmr-workflow"
gv_tools="$HOME/.local/share/gvhmr-tools/uv/0.13.6"
mkdir -p "$HOME/apps" "$gv_assets" "$gv_workflow" "$gv_tools"
python3 "$source_dir/verify-staging.py" "$stage_dir" "$source_dir/versions.json"
tar -xzf "$stage_dir/installers/uv-x86_64-unknown-linux-gnu.tar.gz" -C "$gv_tools" --strip-components=1
export PATH="$gv_tools:$PATH"
gv_commit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$source_dir/versions.json")
if test -e "$gv_repo"; then
  test "$(git -C "$gv_repo" remote get-url origin)" = https://github.com/ryanrudes/gvhmr || { echo 'Unrelated existing checkout'; exit 1; }
  test -z "$(git -C "$gv_repo" status --porcelain)" || { echo 'Preserve local GVHMR source edits; stopping'; exit 1; }
  test "$(git -C "$gv_repo" rev-parse HEAD)" = "$gv_commit" || { echo 'Existing GVHMR revision differs; stopping'; exit 1; }
else
  git clone "$stage_dir/gvhmr.bundle" "$gv_repo"
  git -C "$gv_repo" remote set-url origin https://github.com/ryanrudes/gvhmr
  git -C "$gv_repo" checkout --detach "$gv_commit"
fi
cd "$gv_repo"
python3 - "$source_dir/versions.json" <<'PY'
import hashlib, json, sys
from pathlib import Path
expected = json.loads(Path(sys.argv[1]).read_text())['uvLockSha256']
if hashlib.sha256(Path('uv.lock').read_bytes()).hexdigest() != expected:
    raise ValueError('The upstream lockfile differs from the reviewed revision')
PY
# The published lock and explicit backend are authoritative, never Windows Python.
uv python install 3.12.12
uv sync --frozen --inexact --python 3.12.12 --extra preproc --extra cu128
bin/gvhmr config set checkpoints "$gv_assets/checkpoints"
bin/gvhmr config set body_models "$gv_assets/body_models"
bin/gvhmr config set scene "$gv_assets/scene"
bin/gvhmr env record --torch cu128 --extras preproc
mkdir -p "$gv_assets/checkpoints" "$gv_assets/body_models/smplx" "$gv_assets/body_models/smpl"
cp -a --update=none "$stage_dir/checkpoints/." "$gv_assets/checkpoints/"
python3 - "$source_dir/versions.json" "$gv_assets" <<'PY'
import hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[2])
for entry in json.loads(Path(sys.argv[1]).read_text())['downloads']:
    if not entry['path'].startswith('checkpoints/'): continue
    digest = hashlib.sha256()
    with (root/entry['path']).open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''): digest.update(block)
    if digest.hexdigest() != entry['sha256']: raise ValueError('Existing model differs; preserving it and stopping')
PY
cp "$source_dir/"*.py "$source_dir/versions.json" "$gv_workflow/"
.venv/bin/python "$gv_workflow/gpu_check.py" --output "$gv_assets/gpu-check.json"
bin/gvhmr info
uv pip freeze > "$gv_assets/installed-packages.txt"
dpkg-query -W > "$gv_assets/ubuntu-packages.txt"
git rev-parse HEAD > "$gv_assets/source-commit.txt"
uv --version > "$gv_assets/uv-version.txt"
printf '\nGVHMR environment configured. GPU evidence: %s/gpu-check.json\n' "$gv_assets"
if ! test -f "$gv_assets/body_models/smplx/SMPLX_NEUTRAL.npz"; then
  printf 'Next: run Authenticate-GVHMR.cmd to supply your own registered SMPL-X account.\n'
fi
