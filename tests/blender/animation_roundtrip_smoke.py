"""Run only against the private snapshot, never an artist's source .blend."""
import importlib
import json
from pathlib import Path
import sys
import time

import addon_utils
import bpy

repo = Path(sys.argv[sys.argv.index('--') + 1])
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for key in list(sys.modules):
    if key == 'animation_roundtrip' or key.startswith('animation_roundtrip.'):
        del sys.modules[key]
sys.path.insert(0, str(repo / 'tests/blender'))
from cascadeur_official_roundtrip import pose_samples, differences, request
sys.path.insert(0, str(repo / 'blender/addons'))
import animation_roundtrip as workflow

output = Path(bpy.data.filepath).parent / 'two-button-validation'
output.mkdir(exist_ok=True)
assert Path(bpy.data.filepath).name == 'snapshot.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(output / 'test-source.blend'), copy=False)
addon_utils.enable('bl_ext.user_default.cascadeur_bridge')
extra = sys.argv[sys.argv.index('--') + 2:]
if extra:
    bpy.context.preferences.addons['bl_ext.user_default.cascadeur_bridge'].preferences.csc_exe_path = extra[0]
workflow.register()
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene
scene.frame_start, scene.frame_end = 30, 35
# A narrower playback preview must never truncate the transferred scene.
scene.use_preview_range = True
scene.frame_preview_start, scene.frame_preview_end = 31, 32
rigs = [o for o in scene.objects if o.type == 'ARMATURE']
rig = next(o for o in rigs if '.Black.' in o.name)
bpy.ops.object.select_all(action='DESELECT')
rig.hide_set(False)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
frames = range(30, 36)
original = pose_samples(scene, rigs, frames)
objects = set(bpy.data.objects)
old_action = rig.animation_data.action
report = {'passed': False}


def click(operation):
    answer = getattr(bpy.ops.animation, 'send_cascadeur' if operation == 'send' else 'import_cascadeur')()
    assert answer == {'FINISHED'}, answer
    job = workflow._running
    assert job
    while job['process'].poll() is None:
        time.sleep(1)
    workflow._running = None
    answer = workflow.finish(job)
    return job, answer


try:
    job, answer = click('send')
    root = Path(job['current']['revision'])
    (root / 'roundtrip-test.json').write_text('{}')
    report['revision'] = str(root)
    report['native_frames'] = answer['frames']
    before_hash = __import__('hashlib').sha256((root / 'Animation.casc').read_bytes()).hexdigest()
    job2, answer = click('send')
    report['unchanged_send_reopens'] = job2['operation'] == 'open' and job2['current']['revision'] == str(root)
    report['unchanged_send_preserves_project'] = before_hash == __import__('hashlib').sha256((root / 'Animation.casc').read_bytes()).hexdigest()
    click('return')
    first = pose_samples(scene, rigs, frames)
    report['unchanged_error'] = differences(original, first)
    report['source_action_kept'] = old_action in bpy.data.actions.values() and old_action.use_fake_user
    click('return')
    second = pose_samples(scene, rigs, frames)
    report['repeat_error'] = differences(first, second)
    report['no_duplicate_objects'] = set(bpy.data.objects) == objects
    exe = Path(bpy.context.preferences.addons['bl_ext.user_default.cascadeur_bridge'].preferences.csc_exe_path)
    report['native_edit'] = request(exe, 'scripts.project_roundtrip_probe',
                                    {'operation': 'edit_control', 'scene_file': str(root / 'Animation.casc')})
    click('return')
    edited = pose_samples(scene, rigs, frames)
    report['edit_effect'] = differences(second, edited, {rig.name})
    report['unselected_error'] = differences(original, edited, {o.name for o in rigs if o != rig})
    click('return')
    report['edited_repeat'] = differences(edited, pose_samples(scene, rigs, frames))
    # User changes while the worker runs must block assignment.
    conflict = workflow.launch(bpy.context, 'return')
    while conflict['process'].poll() is None:
        time.sleep(1)
    workflow._running = None
    curve = workflow.common.curves(rig)[0]
    previous = curve.keyframe_points[0].co.y
    curve.keyframe_points[0].co.y += .1
    curve.update()
    changed_action = rig.animation_data.action
    try:
        workflow.finish(conflict)
        raise AssertionError('Concurrent Blender edit was not rejected')
    except RuntimeError as exc:
        assert 'changed during transfer' in str(exc)
        report['concurrent_edit_protected'] = rig.animation_data.action == changed_action
    try:
        workflow.launch(bpy.context, 'return')
        raise AssertionError('Changed source was not rejected')
    except ValueError as exc:
        assert 'changed since Send' in str(exc)
        report['changed_source_protected'] = True
    curve.keyframe_points[0].co.y = previous
    curve.update()
    report['passed'] = (report['unchanged_error']['max_position_m'] < .001 and
                        report['unchanged_error']['max_rotation_rad'] < .001 and
                        report['repeat_error']['max_position_m'] < .00001 and
                        report['source_action_kept'] and report['no_duplicate_objects'] and
                        report['unchanged_send_reopens'] and report['unchanged_send_preserves_project'] and
                        report['edit_effect']['max_position_m'] > .01 and
                        report['unselected_error']['max_position_m'] == 0 and
                        report['edited_repeat']['max_position_m'] < .00001 and
                        report['concurrent_edit_protected'] and report['changed_source_protected'])
except Exception:
    report['exception'] = __import__('traceback').format_exc()
(output / 'report.json').write_text(json.dumps(report, indent=2))
print('TWO_BUTTON_RESULT', json.dumps(report), flush=True)
if not report['passed']:
    raise SystemExit(1)
