"""Real scene-strip/audio roundtrip in copied Blender/native projects only."""
import addon_utils
import bpy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

repo, executable, case = sys.argv[sys.argv.index('--')+1:]
repo, executable = Path(repo), Path(executable)
assert Path(bpy.data.filepath).name == 'snapshot.blend'
root = Path(bpy.data.filepath).parent/('e2e-'+case+'-'+str(time.time_ns()))
root.mkdir()
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for key in list(sys.modules):
    if key == 'animation_roundtrip' or key.startswith('animation_roundtrip.'):
        del sys.modules[key]
sys.path.insert(0, str(repo/'blender/addons'))
sys.path.insert(0, str(repo/'tests/blender'))
import animation_roundtrip as workflow
from cascadeur_official_roundtrip import pose_samples, differences, close_enough
addon_utils.enable('bl_ext.user_default.cascadeur_bridge')
bpy.context.preferences.addons['bl_ext.user_default.cascadeur_bridge'].preferences.csc_exe_path = str(executable)
workflow.register()
scene = bpy.data.scenes['SH010_Opening' if case == 'opening' else 'SH030_Exit']
bpy.context.window.scene = scene
scene.frame_end = 55 if case == 'opening' else 12
original_rate = scene.render.fps, scene.render.fps_base
rig = next(obj for obj in scene.objects if obj.type == 'ARMATURE' and '.Red.' in obj.name)
bpy.ops.object.select_all(action='DESELECT')
rig.hide_set(False)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.wm.save_as_mainfile(filepath=str(root/'source.blend'))
expected = pose_samples(scene, [rig], range(scene.frame_start, scene.frame_end+1))

def transfer(operation):
    job = workflow.launch(bpy.context, operation)
    while job['process'].poll() is None:
        time.sleep(1)
    workflow._running = None
    return job, workflow.finish(job)

job, answer = transfer('send')
revision = Path(job['current']['revision'])
assert answer['fps'] == 12 and answer['frames'] == scene.frame_end-scene.frame_start+1, answer
assert answer['audio']['status'] == 'ready', answer
assert answer['audio']['native_values']['start_frame'] == (45 if case == 'opening' else 0), answer
assert answer['audio']['native_values']['start_offset'] == 0, answer
assert not answer['audio']['native_values']['mute'], answer
digest = hashlib.sha256((revision/'Animation.casc').read_bytes()).hexdigest()
again, reopened = transfer('send')
assert again['operation'] == 'open' and not reopened['audio']['changed'], reopened
assert hashlib.sha256((revision/'Animation.casc').read_bytes()).hexdigest() == digest, 'Unchanged send rewrote native animation'
back, returned = transfer('return')
actual = pose_samples(scene, [rig], range(scene.frame_start, scene.frame_end+1))
error = differences(expected, actual)
assert close_enough(error), error
assert (scene.render.fps, scene.render.fps_base) == original_rate
report = {'status':'completed','case':case,'revision':str(revision),'native':answer,'unchangedReopen':True,
          'return':returned,'error':error,'blenderFpsUnchanged':True}
(root/'report.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
print('AUDIO_ROUNDTRIP_VERIFIED',json.dumps(report,default=str),flush=True)
