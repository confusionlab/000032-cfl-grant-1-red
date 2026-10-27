"""Real-asset relative-return and legacy-link regression; never writes artist files.

blender --background REVISION/snapshot.blend --python THIS -- REPOSITORY
"""
import addon_utils
import bpy
import json
from pathlib import Path
import sys
import tempfile

repo = Path(sys.argv[sys.argv.index('--') + 1])
root = Path(bpy.data.filepath).parent
assert Path(bpy.data.filepath).name == 'snapshot.blend'
if 'animation_roundtrip' in bpy.context.preferences.addons:
    addon_utils.disable('animation_roundtrip', default_set=False)
for key in list(sys.modules):
    if key == 'animation_roundtrip' or key.startswith('animation_roundtrip.'):
        del sys.modules[key]
sys.path.insert(0, str(repo / 'blender/addons'))
sys.path.insert(0, str(repo / 'blender/addons/animation_roundtrip'))
import animation_roundtrip as workflow
import worker
from worker import legacy_pose_references
from common import curves, group_fingerprint, legacy_group_fingerprint

output = Path(tempfile.mkdtemp(prefix='relative-animation-regression-'))
meta = json.loads((root / 'manifest.json').read_text())
current = json.loads((root.parent / 'current.json').read_text())
assert 'signature_version' not in current, 'Use a legacy fixture to exercise migration'
scene = bpy.data.scenes[meta['scene']]
bpy.context.window.scene = scene
rigs = [scene.objects[i['name']] for i in meta['characters']] if 'characters' in meta else [scene.objects[meta['rig']]]
source_actions = [(r.animation_data.action, r.animation_data.action_slot) for r in rigs]
source_defaults = workflow.common.pose_defaults(rigs)
source_frame = scene.frame_current
references = legacy_pose_references(root, scene, rigs, current['source_signature'], current.get('applied_signature'))
assert references['applied'] and references.get('applied_result'), 'Existing imported animation must be verifiable'
assert legacy_group_fingerprint(scene, rigs) == current['source_signature'], 'Migration changed source pose defaults'
old_result = json.loads(Path(references['applied_result']).read_text())
calls = []
real_request = worker.request
def saved_export(_executable, operation, revision):
    assert operation == 'return' and revision == root
    calls.append(operation)
    return {'status': 'completed', 'file': old_result['file'],
            'frames': old_result.get('returned_frames', old_result['frames'])}
worker.request = saved_export
worker_job = {'revision': str(root), 'result': str(output / 'worker-result.json'), 'executable': 'unused',
              'operation': 'return', 'verify_legacy_pose': True, 'pose_signature': 'invalid bone edit',
              'legacy_source_signature': current['source_signature'],
              'legacy_applied_signature': current.get('applied_signature')}
try:
    try:
        worker.run(worker_job)
        raise AssertionError('Legacy bone edits reached native export')
    except ValueError as exc:
        assert 'bone animation changed' in str(exc)
    assert not calls
    worker_job['pose_signature'] = references['applied']
    answer = worker.run(worker_job)
    assert calls == ['return']
finally:
    worker.request = real_request
frames = sorted(set([meta['start'], min(meta['end'], meta['start'] + 99),
                     min(meta['end'], meta['start'] + 206), meta['end']]))
expected = {}
for frame in frames:
    scene.frame_set(frame)
    expected[frame] = {r.name: {b.name: b.matrix.copy() for b in r.pose.bones} for r in rigs}
# A first return into a sparse/static source must roll back its unkeyed defaults.
for rig, (action, slot) in zip(rigs, source_actions):
    rig.animation_data.action = action
    rig.animation_data.action_slot = slot
workflow.common.restore_pose_defaults(rigs, source_defaults)
scene.frame_set(source_frame)
bpy.ops.wm.save_as_mainfile(filepath=str(output / 'test-source.blend'))
fault_result = output / 'fault-result.json'
fault_result.write_text(json.dumps(answer))
fault_job = {'source': bpy.data.filepath, 'scene': scene.name, 'rig': rigs[0].name, 'rigs': [r.name for r in rigs],
             'signature': group_fingerprint(scene, rigs), 'operation': 'return', 'result': fault_result,
             'current': dict(current), 'receipt': output / 'fault-current.json'}
writer = workflow.write_json
def fail_receipt(*_args, **_kw):
    raise OSError('Injected first-return receipt failure')
workflow.write_json = fail_receipt
try:
    try:
        workflow.finish(fault_job)
        raise AssertionError('Injected receipt error was ignored')
    except OSError:
        pass
finally:
    workflow.write_json = writer
assert group_fingerprint(scene, rigs) == references['source'], 'Failed return changed unkeyed source pose'
# Restore the action that the previous companion actually imported.
data = json.loads(Path(references['applied_result']).read_text())
old_plans = data.get('actions', [dict(rig=rigs[0].name, action=data.get('action'), slot=data.get('slot'))])
old_by_rig = {p['rig']: p for p in old_plans}
with bpy.data.libraries.load(data['library'], link=False) as (source, target):
    target.actions = [old_by_rig[r.name]['action'] for r in rigs]
for rig, action in zip(rigs, target.actions):
    rig.animation_data.action = action
    rig.animation_data.action_slot = action.slots[old_by_rig[rig.name]['slot']]
pose_signature = group_fingerprint(scene, rigs)
assert pose_signature == references['applied']
parents = []
for index, rig in enumerate(rigs):
    empty = bpy.data.objects.new('New placement ' + str(index), None)
    scene.collection.objects.link(empty)
    empty.location = (4 + index * 3, -2, 1)
    empty.rotation_euler.z = .5 + index * .2
    empty.scale = (1.3, 1.3, 1.3)
    rig.parent = empty
    rig.rotation_mode = 'XYZ'
    rig.rotation_euler.z += .3
    rig.scale *= 1.1
    for frame, x in [(meta['start'], 2.0), (meta['end'], 5.0)]:
        rig.location.x = x
        rig.keyframe_insert('location', frame=frame)
    parents.append(empty)
assert group_fingerprint(scene, rigs) == pose_signature, 'Placement invalidated the bone guard'
assert legacy_group_fingerprint(scene, rigs) != current['applied_signature']
bpy.ops.wm.save_as_mainfile(filepath=str(output / 'test-source.blend'))
result_path = output / 'result.json'
result_path.write_text(json.dumps(answer))
job = {'source': bpy.data.filepath, 'scene': scene.name, 'rig': rigs[0].name, 'rigs': [r.name for r in rigs],
       'signature': pose_signature, 'operation': 'return', 'result': result_path,
       'current': current, 'receipt': output / 'current.json'}
old_actions = [r.animation_data.action for r in rigs]
object_channels = {r.name: [(c.data_path, c.array_index, [tuple(p.co) for p in c.keyframe_points])
                          for c in curves(r) if c.data_path in workflow.common.PLACEMENT_PATHS] for r in rigs}
workflow.finish(job)
assert current['signature_version'] == 'pose-v1'
assert all(a.use_fake_user for a in old_actions)
for rig, empty in zip(rigs, parents):
    assert rig.parent == empty
    assert object_channels[rig.name] == [(c.data_path, c.array_index, [tuple(p.co) for p in c.keyframe_points])
                                       for c in curves(rig) if c.data_path in workflow.common.PLACEMENT_PATHS]
worst = 0.0
for frame in frames:
    scene.frame_set(frame)
    for rig in rigs:
        for bone in rig.pose.bones:
            wanted = expected[frame][rig.name][bone.name]
            worst = max(worst, (bone.matrix.translation - wanted.translation).length)
assert worst < .001, worst
# Moving a parent DURING an asynchronous return is allowed, too.
job['signature'] = group_fingerprint(scene, rigs)
parents[0].location.x += 3
workflow.finish(job)
# A bone edit still rejects the entire group before either action is assigned.
job['signature'] = group_fingerprint(scene, rigs)
bone_curve = next(c for c in curves(rigs[-1]) if c.data_path.startswith('pose.bones['))
bone_curve.keyframe_points[0].co.y += .1
bone_curve.update()
actions = [r.animation_data.action for r in rigs]
try:
    workflow.finish(job)
    raise AssertionError('Bone edit was not protected')
except RuntimeError as exc:
    assert 'changed during transfer' in str(exc)
assert actions == [r.animation_data.action for r in rigs]
print('PLACEMENT_REGRESSION', json.dumps({'passed': True, 'rigs': len(rigs), 'max_local_position_error_m': worst,
                                        'output': str(output)}), flush=True)
