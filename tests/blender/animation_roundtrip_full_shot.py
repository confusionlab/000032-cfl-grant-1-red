"""Full-shot integration test. Input must be the private snapshot.blend."""
import addon_utils
import bpy
import json
from pathlib import Path
import sys
import time

repo = Path(sys.argv[sys.argv.index('--') + 1])
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for key in list(sys.modules):
    if key == 'animation_roundtrip' or key.startswith('animation_roundtrip.'):
        del sys.modules[key]
sys.path.insert(0, str(repo / 'blender/addons'))
sys.path.insert(0, str(repo / 'tests/blender'))
import animation_roundtrip as workflow
from cascadeur_official_roundtrip import pose_samples, differences

assert Path(bpy.data.filepath).name == 'snapshot.blend'
output = Path(bpy.data.filepath).parent / 'two-button-full-shot'
output.mkdir(exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(output / 'test-source.blend'))
workflow.register()
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene
scene.use_preview_range = False
rigs = [o for o in scene.objects if o.type == 'ARMATURE']
rig = next(o for o in rigs if '.Black.' in o.name)
bpy.ops.object.select_all(action='DESELECT')
rig.hide_set(False)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
frames = range(scene.frame_start, scene.frame_end + 1)
original = pose_samples(scene, rigs, frames)
report = {'passed': False, 'frames': [scene.frame_start, scene.frame_end]}


def click(operation):
    result = getattr(bpy.ops.animation, 'send_cascadeur' if operation == 'send' else 'import_cascadeur')()
    assert result == {'FINISHED'}, result
    job = workflow._running
    while job['process'].poll() is None:
        time.sleep(1)
    workflow._running = None
    return job, workflow.finish(job)


try:
    job, answer = click('send')
    report['revision'] = job['current']['revision']
    report['native_frames'] = answer['frames']
    click('return')
    report['unchanged_error'] = differences(original, pose_samples(scene, rigs, frames))
    report['passed'] = (report['native_frames'] == len(frames) and
                        report['unchanged_error']['max_position_m'] < .001 and
                        report['unchanged_error']['max_rotation_rad'] < .001)
except Exception:
    report['exception'] = __import__('traceback').format_exc()
(output / 'report.json').write_text(json.dumps(report, indent=2))
print('FULL_SHOT_RESULT', json.dumps(report), flush=True)
if not report['passed']:
    raise SystemExit(1)
