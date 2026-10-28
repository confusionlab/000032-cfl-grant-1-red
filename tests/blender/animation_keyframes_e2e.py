"""New private transfer only: verify authored keys on a full real scene or one rig."""
import addon_utils
import bpy
import json
from pathlib import Path
import sys
import time

repo, executable, case = sys.argv[sys.argv.index('--')+1:]
repo, executable = Path(repo), Path(executable)
root = Path(bpy.data.filepath).parent
assert Path(bpy.data.filepath).name == 'snapshot.blend' and (root/'keyframes-test.json').exists()
output = root/('keys-'+case+'-'+str(time.time_ns()))
output.mkdir()
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for key in list(sys.modules):
    if key == 'animation_roundtrip' or key.startswith('animation_roundtrip.'):
        del sys.modules[key]
sys.path.insert(0, str(repo/'blender/addons'))
import animation_roundtrip as workflow
addon_utils.enable('bl_ext.user_default.cascadeur_bridge')
bpy.context.preferences.addons['bl_ext.user_default.cascadeur_bridge'].preferences.csc_exe_path = str(executable)
workflow.register()
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene
rigs = sorted([o for o in scene.objects if o.type == 'ARMATURE'], key=lambda o: o.name)
if case == 'single':
    rigs = [rigs[0]]
    scene.frame_start, scene.frame_end = 1, 41
bpy.ops.object.select_all(action='DESELECT')
for rig in rigs:
    rig.hide_set(False)
    rig.select_set(True)
bpy.context.view_layer.objects.active = rigs[0]
bpy.ops.wm.save_as_mainfile(filepath=str(output/'source.blend'))
expected = workflow.keyframe_plan(scene, rigs)
job = workflow.launch(bpy.context, 'send')
while job['process'].poll() is None:
    time.sleep(1)
workflow._running = None
answer = workflow.finish(job)
assert answer['frames'] == scene.frame_end-scene.frame_start+1
assert answer['keyframes']['policy'] == expected['policy']
assert all(item['frames'] in [c['frames'] for c in expected['characters']] for item in answer['keyframes']['layers'])
assert max(len(item['frames']) for item in answer['keyframes']['layers']) < answer['frames']
revision = Path(job['current']['revision'])
meta = json.loads((revision/'manifest.json').read_text())
assert meta['keyframes'] == expected
report = {'status':'completed', 'revision':str(revision), 'expected':expected,
          'native':answer['keyframes'], 'frames':answer['frames']}
(output/'report.json').write_text(json.dumps(report,indent=2))
print('AUTHORED_KEYS_VERIFIED',json.dumps({'revision':str(revision), 'frames':answer['frames'],
      'characters':[{ 'rig':c['rig'], 'authored':len(c['source_frames']), 'native_keys':len(c['frames'])} for c in expected['characters']]}),flush=True)
