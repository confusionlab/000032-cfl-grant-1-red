"""Real-character E2E in a disposable Blender snapshot and separate Cascadeur install."""
import addon_utils
import bpy
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

args = sys.argv[sys.argv.index('--') + 1:]
repo, executable = Path(args[0]), Path(args[1])
length = int(args[2]) if len(args) > 2 else 6
assert Path(bpy.data.filepath).name == 'snapshot.blend'
output = Path(bpy.data.filepath).parent / ('group-e2e-' + str(length) + '-' + str(time.time_ns()))
output.mkdir(exist_ok=True)
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for key in list(sys.modules):
    if key == 'animation_roundtrip' or key.startswith('animation_roundtrip.'):
        del sys.modules[key]
sys.path.insert(0, str(repo / 'blender/addons'))
sys.path.insert(0, str(repo / 'tests/blender'))
import animation_roundtrip as workflow
from cascadeur_official_roundtrip import pose_samples, differences, close_enough, request

addon_utils.enable('bl_ext.user_default.cascadeur_bridge')
bpy.context.preferences.addons['bl_ext.user_default.cascadeur_bridge'].preferences.csc_exe_path = str(executable)
workflow.register()
scene = bpy.data.scenes['SH030_Exit']
bpy.context.window.scene = scene
scene.frame_start, scene.frame_end = (30, 30 + length - 1) if length < 2180 else (1, 2180)
scene.use_preview_range = True
scene.frame_preview_start, scene.frame_preview_end = 31, 32
red = next(o for o in scene.objects if o.type == 'ARMATURE' and '.Red.' in o.name)
# The artist's Red clip is static here. Add independent blocking to its real
# rig in this disposable fixture so BOTH animated action paths are exercised.
slot = red.animation_data.action_slot.identifier
red.animation_data.action = red.animation_data.action.copy()
red.animation_data.action_slot = red.animation_data.action.slots[slot]
scene.frame_set(scene.frame_start)
hips = red.pose.bones['mixamorig:Hips']
assert hips.rotation_mode == 'QUATERNION'
rotation = hips.rotation_quaternion.copy()
hips.keyframe_insert('rotation_quaternion', frame=scene.frame_start)
from mathutils import Quaternion
scene.frame_set(scene.frame_end)
hips.rotation_quaternion = Quaternion((1, 0, 0), .25) @ rotation
hips.keyframe_insert('rotation_quaternion', frame=scene.frame_end)
bpy.ops.wm.save_as_mainfile(filepath=str(output / 'test-source.blend'))
rigs = sorted([o for o in scene.objects if o.type == 'ARMATURE'], key=lambda o: o.name)
assert len(rigs) == 2
objects = set(bpy.data.objects)
rests = {r.name: {b.name: [list(row) for row in b.matrix_local] for b in r.data.bones} for r in rigs}
original_actions = [r.animation_data.action for r in rigs]


def select(items):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in items:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = items[-1]


def click(op):
    result = getattr(bpy.ops.animation, 'send_cascadeur' if op == 'send' else 'import_cascadeur')()
    assert result == {'FINISHED'}, result
    job = workflow._running
    while job['process'].poll() is None:
        time.sleep(1)
    workflow._running = None
    return job, workflow.finish(job)


frames = range(scene.frame_start, scene.frame_end + 1)
before = pose_samples(scene, rigs, frames)
report = {'passed': False, 'length': length}
try:
    select(rigs)
    # Selection order and selecting a mesh as well must not change group identity.
    signature = workflow.group_fingerprint(scene, workflow.characters(bpy.context))
    select(list(reversed(rigs)))
    assert signature == workflow.group_fingerprint(scene, workflow.characters(bpy.context))
    skin = next(o for o in scene.objects if o.type == 'MESH' and any(
        m.type == 'ARMATURE' and m.object in rigs for m in o.modifiers))
    select([*rigs, skin])
    assert workflow.characters(bpy.context) == rigs
    job, answer = click('send')
    root = Path(job['current']['revision'])
    report['revision'] = str(root)
    assert answer['frames'] == length
    assert answer['keyframes']['policy'] == 'blender-keys-v1'
    expected_keys = workflow.keyframe_plan(scene, rigs)
    assert len(answer['keyframes']['layers']) > 0
    for item in answer['keyframes']['layers']:
        assert item['frames'] in [c['frames'] for c in expected_keys['characters']]
    (root / 'roundtrip-test.json').write_text('{}')
    def probe(operation, **kw):
        # GUI-ready PID is unambiguous for this dedicated installation.
        import subprocess
        env = dict(os.environ, GROUP_EXE=str(executable))
        pid = int(subprocess.check_output(['powershell.exe', '-NoProfile', '-Command',
                  'Get-Process cascadeur | Where-Object { $_.Path -eq $env:GROUP_EXE -and $_.MainWindowHandle -ne 0 } | Select-Object -ExpandProperty Id'], env=env, text=True).strip())
        return request(executable, 'scripts.animation_group_probe',
                       dict(operation=operation, revision=str(root), expected_pid=pid, **kw))
    inspected = probe('inspect')
    report['native'] = inspected
    assert len(inspected['ownership']) == 2 and not set(inspected['ownership'][0]) & set(inspected['ownership'][1])
    assert len(inspected['skin_joints']) == 2
    for mesh_name, joints in inspected['skin_joints'].items():
        info = next(info for info in json.loads((root/'manifest.json').read_text())['characters']
                    if mesh_name.rsplit('.', 1)[0] == info['name'].rsplit('.', 1)[0])
        assert len(joints) > 1 and set(joints).issubset(info['bones'].values()), 'Mesh is not bound to its own skeleton'
    import numpy as np
    motion = {name: float(np.max(np.linalg.norm(np.asarray(samples) - np.asarray(samples)[:, :1], axis=2))) / 100
              for name, samples in inspected['joint_motion_cm'].items()}
    report['native_motion_m'] = motion
    assert next(value for name, value in motion.items() if '.Black.' in name) > .5, 'Blocking motion was lost during transfer'
    assert next(value for name, value in motion.items() if '.Red.' in name) > .01, 'Second character blocking motion was lost'
    file_hash = hashlib.sha256((root / 'Animation.casc').read_bytes()).hexdigest()
    reopened, _ = click('send')
    assert reopened['operation'] == 'open' and reopened['current']['revision'] == str(root)
    assert file_hash == hashlib.sha256((root / 'Animation.casc').read_bytes()).hexdigest()
    # Placement changes AFTER Send must keep the shared native link usable.
    pose_signature = workflow.group_fingerprint(scene, rigs)
    for index, rig in enumerate(rigs):
        empty = bpy.data.objects.new('Post-send placement ' + str(index), None)
        scene.collection.objects.link(empty)
        empty.location = (index * 4 + 2, -3, 1)
        empty.rotation_euler.z = .3 * (index + 1)
        empty.scale = (1.2, 1.2, 1.2)
        rig.parent = empty
        rig.rotation_mode = 'XYZ'
        rig.rotation_euler.z += .2
        for frame, x in [(scene.frame_start, 1.0), (scene.frame_end, 2.0)]:
            rig.location.x = x
            rig.keyframe_insert('location', frame=frame)
    assert workflow.group_fingerprint(scene, rigs) == pose_signature
    objects = set(bpy.data.objects)
    before = pose_samples(scene, rigs, frames)
    placement_curves = {r.name: [(c.data_path, c.array_index, [tuple(p.co) for p in c.keyframe_points])
                                for c in workflow.common.curves(r) if c.data_path in workflow.common.PLACEMENT_PATHS]
                        for r in rigs}
    click('return')
    for rig in rigs:
        assert placement_curves[rig.name] == [(c.data_path, c.array_index, [tuple(p.co) for p in c.keyframe_points])
                                             for c in workflow.common.curves(rig) if c.data_path in workflow.common.PLACEMENT_PATHS]
    report['placement_preserved'] = True
    unchanged = pose_samples(scene, rigs, frames)
    report['unchanged'] = differences(before, unchanged)
    assert close_enough(report['unchanged'])
    click('return')
    report['repeat'] = differences(unchanged, pose_samples(scene, rigs, frames))
    assert report['repeat']['max_position_m'] == 0
    # Edit only one character, then the other, proving ownership and routing.
    previous = unchanged
    for index, rig in enumerate(rigs if length <= 6 else []):
        report['edit_' + str(index)] = probe('edit', character=rig.name, delta_cm=[10 if index == 0 else -7, 0, 0])
        for mesh_name, moved in report['edit_' + str(index)]['mesh_moved_cm'].items():
            if mesh_name.rsplit('.', 1)[0] == rig.name.rsplit('.', 1)[0]:
                assert moved > 1, 'The edited skeleton did not deform its mesh'
            else:
                assert moved < .01, 'Editing one character moved the other mesh'
        click('return')
        edited = pose_samples(scene, rigs, frames)
        effect = differences(previous, edited, {rig.name})
        other = differences(previous, edited, {r.name for r in rigs if r != rig})
        assert effect['max_position_m'] > .01 and close_enough(other), (effect, other)
        report['effect_' + str(index)] = effect
        report['other_' + str(index)] = other
        previous = edited
    if length > 6:
        assert all(a.use_fake_user for a in original_actions)
        assert set(bpy.data.objects) == objects
        report['passed'] = True
        (output / 'report.json').write_text(json.dumps(report, indent=2))
        print('GROUP_E2E', json.dumps({k: v for k, v in report.items() if k != 'native'}), flush=True)
        raise SystemExit(0)
    click('return')
    assert differences(previous, pose_samples(scene, rigs, frames))['max_position_m'] == 0
    # A conflict in ONE source character must protect BOTH actions.
    pending = workflow.launch(bpy.context, 'return')
    while pending['process'].poll() is None:
        time.sleep(1)
    workflow._running = None
    # Reject a broken second action slot without assigning either action.
    valid = json.loads(pending['result'].read_text())
    invalid = json.loads(json.dumps(valid))
    invalid['actions'][1]['slot'] = 'OBMissingSlot'
    actions = [r.animation_data.action for r in rigs]
    action_set = set(bpy.data.actions)
    pending['result'].write_text(json.dumps(invalid))
    try:
        workflow.finish(pending)
        raise AssertionError('Invalid second action slot was accepted')
    except RuntimeError as exc:
        assert 'slot is missing' in str(exc)
    assert actions == [r.animation_data.action for r in rigs] and action_set == set(bpy.data.actions)
    pending['result'].write_text(json.dumps(valid))
    # An error AFTER both assignments must roll both back as well.
    writer = workflow.write_json
    def fail_receipt(*_args, **_kw):
        raise OSError('Deliberate test receipt failure')
    workflow.write_json = fail_receipt
    try:
        workflow.finish(pending)
        raise AssertionError('Receipt failure was not propagated')
    except OSError:
        pass
    finally:
        workflow.write_json = writer
    assert actions == [r.animation_data.action for r in rigs] and action_set == set(bpy.data.actions)
    report['atomic_slot_and_receipt_rollback'] = True
    curve = next(c for c in workflow.common.curves(rigs[1]) if c.data_path.startswith('pose.bones['))
    curve.keyframe_points[0].co.y += .1
    curve.update()
    actions = [r.animation_data.action for r in rigs]
    try:
        workflow.finish(pending)
        raise AssertionError('Group conflict was not rejected')
    except RuntimeError as exc:
        assert 'changed during transfer' in str(exc)
    assert actions == [r.animation_data.action for r in rigs]
    report['atomic_conflict_protection'] = True
    assert all(a.use_fake_user for a in original_actions)
    assert set(bpy.data.objects) == objects
    assert rests == {r.name: {b.name: [list(row) for row in b.matrix_local] for b in r.data.bones} for r in rigs}
    report['passed'] = True
except Exception:
    report['exception'] = traceback.format_exc()
(output / 'report.json').write_text(json.dumps(report, indent=2))
print('GROUP_E2E', json.dumps({k: v for k, v in report.items() if not k.startswith('edit_') and k != 'native'}), flush=True)
if not report['passed']:
    raise SystemExit(1)
