"""Install file-local bridge controls/launcher without rewriting the .blend."""
import argparse
import json
import shlex
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--folder', required=True)
args = parser.parse_args()
folder = Path(args.folder).resolve()
repo = Path(__file__).resolve().parents[1]
if not (folder / 'Simple Blender.blend').is_file():
    raise FileNotFoundError('Simple Blender.blend was not found in ' + str(folder))
config = {'repo': str(repo), 'output': str(repo/'public/bridge'), 'url': 'http://127.0.0.1:5173/bridge.html'}
(folder/'bridge-config.json').write_text(json.dumps(config, indent=2))
helper = (repo/'tools/simple_blender_tools.py').read_text()
helper += '''\n# File-local bridge registration; does not change scene data.\nif __name__ == '__main__':
    import runpy
    from pathlib import Path
    import json
    cfg = json.loads((Path(bpy.data.filepath).parent / 'bridge-config.json').read_text())
    runpy.run_path(str(Path(cfg['repo']) / 'tools/simple_bridge_runtime.py'), run_name='__main__')
'''
(folder/'Simple Blender Tools.py').write_text(helper)
node = Path('/Users/kihaahn/.nvm/versions/node/v24.7.0/bin/node')
node_cmd = shlex.quote(str(node)) if node.exists() else 'node'
launcher = f'''#!/bin/zsh
set -eu
task_dir="${{0:A:h}}"
repo={shlex.quote(str(repo))}
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
mkdir -p "$repo/local/simple-bridge"
if ! curl --fail --silent http://127.0.0.1:5173/__bridge/status >/dev/null; then
    cd "$repo"
    nohup {node_cmd} "$repo/node_modules/vite/bin/vite.js" --host 127.0.0.1 --port 5173 --strictPort > "$repo/local/simple-bridge/server.log" 2>&1 &
fi
open 'http://127.0.0.1:5173/bridge.html'
open -na '/Applications/Blender/Blender.app' --args "$task_dir/Simple Blender.blend" --python "$task_dir/Simple Blender Tools.py"
'''
(folder/'Open Simple Blender.command').write_text(launcher)
(folder/'Open Simple Blender.command').chmod(0o755)
(folder/'BRIDGE WORKFLOW.txt').write_text('''SIMPLE BLENDER -> THREE.JS

Open "Open Simple Blender.command" to start the local renderer and Blender
with the file-local tools. No installed paint add-on is changed.

Blender N sidebar > Simple Blender > three.js Bridge:
  Push to three.js: snapshots unsaved edits, refreshes shared assets in an
  isolated process, exports changed shots and the master edit atomically.
  Push Edit Only: sends trims/cut order/soundtrack without geometry exports.
  Open three.js Preview: http://127.0.0.1:5173/bridge.html

Browser: Full edit or one shot; Source for fast animation review; Paint for
live oil rendering. Paint presets survive pushes and browser reloads.
Render frame saves PNG. Render selected sequence saves MP4; the original
painted PNG frames remain in the renderer's local/bridge-renders folder.

Native crowd root movement is exported as compact placement tracks. The
crowd uses the shared character prototype's evaluated starting pose; use
independent rigged asset instances for individually animated crowd members.
Master cuts and soundtrack timing are supported. Unsupported sequencer
effects/retiming fail explicitly and preserve the previous browser preview.

Push does not save over this .blend. Use Blender Save normally to preserve
your authoring edits. Existing open windows need the updated tools loaded:
run the folder's "Simple Blender Tools.py" in the Text Editor, or open via
the launcher. The embedded older helper remains untouched to protect edits.
''')
print('BRIDGE_CONFIGURED', folder)
