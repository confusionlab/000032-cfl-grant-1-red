#!/usr/bin/env bash
# Run only inside the separately named, newly imported GVHMR Ubuntu distribution.
set -euo pipefail
source_dir=${1:?workflow source directory required}
stage_dir=${2:?verified staging directory required}
owner_id=${3:?installation ownership id required}
test "$(id -u)" = 0
. /etc/os-release
test "$ID" = ubuntu && test "$VERSION_ID" = 24.04
marker=/etc/gvhmr-workstation-id
if test -f "$marker" && test "$(cat "$marker")" != "$owner_id"; then
  echo 'This Ubuntu belongs to another setup. Stopping.' >&2; exit 1
fi
printf '%s\n' "$owner_id" > "$marker"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl git python3 python3-venv \
  build-essential pkg-config ffmpeg libimage-exiftool-perl libglib2.0-0t64 \
  libgl1 libegl1 libopengl0 libegl-mesa0 libglx-mesa0 libgl1-mesa-dri mesa-utils sudo
if ! id kiha >/dev/null 2>&1; then useradd --create-home --shell /bin/bash --groups sudo kiha; fi
# The account starts password-locked; Windows can launch it through WSL without
# a Linux password. No new sudo exception or stored password is introduced.
python3 - <<'PY'
import configparser
from pathlib import Path
p = Path('/etc/wsl.conf')
c = configparser.ConfigParser()
if p.exists(): c.read(p)
if not c.has_section('user'): c.add_section('user')
c.set('user', 'default', 'kiha')
with p.open('w') as f: c.write(f)
PY
runuser -u kiha -- bash "$source_dir/bootstrap-user.sh" "$source_dir" "$stage_dir"
