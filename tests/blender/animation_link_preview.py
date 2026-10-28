"""Real-scene sidebar/Send agreement. Native transport is mocked; artist files untouched."""
import addon_utils
import bpy
import json
from pathlib import Path
import sys
import time

repo = Path(sys.argv[sys.argv.index('--')+1])
assert Path(bpy.data.filepath).name == 'snapshot.blend'
output = Path(bpy.data.filepath).parent/('link-status-'+str(time.time_ns()))
output.mkdir()
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for name in list(sys.modules):
    if name == 'animation_roundtrip' or name.startswith('animation_roundtrip.'):
        del sys.modules[name]
sys.path.insert(0, str(repo/'blender/addons'))
import animation_roundtrip as workflow
addon_utils.enable('bl_ext.user_default.cascadeur_bridge')
workflow.register()
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene
rigs = sorted([o for o in scene.objects if o.type == 'ARMATURE'], key=lambda o: o.name)

def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[-1]

select(rigs)
bpy.ops.wm.save_as_mainfile(filepath=str(output/'source.blend'))
assert workflow.link_preview(bpy.context, rigs)['reason'] == 'first'

class NoNativeProcess:
    def __init__(self, args, **kwargs):
        self.job = json.loads(Path(args[-1]).read_text())
    def poll(self):
        return None

workflow.subprocess.Popen = NoNativeProcess
job = workflow.launch(bpy.context, 'send')
assert job['operation'] == job['process'].job['operation'] == 'prepare'
revision = Path(job['current']['revision'])
native = revision/'Animation.casc'
native.write_bytes(b'Owned test placeholder: no native process reads this file')
job['result'].write_text(json.dumps({'status':'completed'}))
workflow.finish(job)
workflow._running = None

assert workflow.link_preview(bpy.context, rigs)['action'] == 'checking'
workflow._preview_changed = 0
workflow.refresh_link_previews()
preview = workflow.link_preview(bpy.context, rigs)
assert preview['action'] == 'open' and Path(preview['file']) == native
cached = workflow._preview_cache.copy()
assert workflow.link_preview(bpy.context, rigs) == preview and cached == workflow._preview_cache
again = workflow.launch(bpy.context, 'send')
workflow._running = None
assert again['operation'] == again['process'].job['operation'] == 'open'
assert again['current']['revision'] == str(revision)

# Exact selection identity: a Red+Black link is not a Red-only link.
red = next(r for r in rigs if '.Red.' in r.name)
select([red])
assert workflow.link_preview(bpy.context, [red])['reason'] == 'first'
skin = next(o for o in scene.objects if o.type == 'MESH' and any(
    m.type == 'ARMATURE' and m.object == red for m in o.modifiers))
select([red, skin])
assert workflow.characters(bpy.context) == [red]
assert workflow.link_preview(bpy.context, workflow.characters(bpy.context))['reason'] == 'first'

# A real action edit invalidates the cached prediction through the depsgraph.
select(rigs)
generation = workflow._preview_generation
curve = next(c for c in workflow.common.curves(rigs[0]) if c.data_path.startswith('pose.bones['))
curve.keyframe_points[0].co.y += .1
curve.update()
rigs[0].animation_data.action.update_tag()
bpy.context.view_layer.update()
assert workflow._preview_generation > generation
assert workflow.link_preview(bpy.context, rigs)['action'] == 'checking'
workflow._preview_changed = 0
workflow.refresh_link_previews()
assert workflow.link_preview(bpy.context, rigs)['reason'] == 'changed'
changed = workflow.launch(bpy.context, 'send')
workflow._running = None
assert changed['operation'] == changed['process'].job['operation'] == 'prepare'
assert changed['current']['revision'] != str(revision)
assert native.read_bytes() == b'Owned test placeholder: no native process reads this file'
report = {'passed':True, 'selectionScoped':True, 'previewMatchesSend':True,
          'cachedOutsideDraw':True, 'actionEditInvalidates':True, 'previousNativeUnchanged':True}
(output/'report.json').write_text(json.dumps(report,indent=2))
print('LINK_PREVIEW_VERIFIED', json.dumps(report), flush=True)
