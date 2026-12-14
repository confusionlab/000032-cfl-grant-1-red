"""Verify person scatter fidelity and unchanged authored staging in isolation."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simple_blender_tools as helpers
from export_simple_bridge import CONVERT, inputs, prepare_crowd, sample_crowd


def authored_state():
    result = {}
    for obj in bpy.data.objects:
        if obj.get('sb_source_id', obj.get('sb_id')) == 'crowd.scatter':
            controls = inputs(next(m for m in obj.modifiers if m.type == 'NODES'))
            result[obj.name] = {'matrix': str(obj.matrix_basis), 'controls': {
                k: str(v.value) for k, v in controls.items() if k not in {'Character Source', 'Pick Character'}}}
        else:
            result[obj.name] = {'matrix': str(obj.matrix_basis), 'data': obj.data.name if obj.data else None,
                                'pose': [(b.name, str(b.matrix_basis)) for b in obj.pose.bones] if obj.type == 'ARMATURE' else None}
    return result


parser = argparse.ArgumentParser()
parser.add_argument('--before', required=True)
parser.add_argument('--after', required=True)
parser.add_argument('--report', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
hashes = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (args.before, args.after)}
bpy.ops.wm.open_mainfile(filepath=args.before, use_scripts=False)
before = authored_state()
bpy.ops.wm.open_mainfile(filepath=args.after, use_scripts=False)
after = authored_state()
assert all(after[name] == state for name, state in before.items()), 'Authored transforms/poses/controls changed'
helpers.sync_instances()
refreshed = authored_state()
changes = {name: {'before':state, 'after':refreshed.get(name)} for name,state in before.items() if refreshed.get(name) != state}
if changes:
    print('REFRESH_CHANGES', json.dumps(changes), flush=True)
assert not changes, 'Refresh changed authored staging'
assert not bpy.data.libraries, 'Unexpected external blend dependencies'
report = {'preservedExistingStagingAndPoses': True, 'refreshPreservedStaging': True, 'shots': []}
for scene in sorted((s for s in bpy.data.scenes if s.get('sb_shot')), key=lambda s: s.name):
    bpy.context.window.scene = scene
    scene.frame_set(scene.frame_start)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    scatter = next(o for o in scene.objects if o.get('sb_source_id') == 'crowd.scatter')
    native = [(i.object.original.name, i.matrix_world.copy()) for i in dg.object_instances
              if i.is_instance and i.parent and i.parent.original == scatter and i.object.type == 'MESH']
    assert {name for name, _ in native} == {'Person.005', 'Person.006'}, 'Both variants must appear'
    evaluated = scatter.evaluated_get(dg)
    mesh = evaluated.to_mesh()
    assert len(mesh.vertices) == 0, 'Characters must remain instanced'
    evaluated.to_mesh_clear()
    crowd = prepare_crowd(scene, scatter)
    dg = bpy.context.evaluated_depsgraph_get()
    sample_crowd(crowd, scene.frame_start, dg)
    agents = crowd['frames'][0]['agents']
    assert len(agents) == len(native), 'One person per placement point'
    for agent in agents:
        original = crowd['variants'][crowd['agent_variants'][agent['id']]][0]
        matrix = Matrix.LocRotScale(Vector(agent['position']), Quaternion((agent['rotation'][3], *agent['rotation'][:3])), Vector(agent['scale']))
        expected = CONVERT.inverted() @ matrix @ CONVERT @ Matrix.Translation(-crowd['prototype'].instance_offset) @ original.matrix_world
        assert any(name == original.name and max(abs(a-b) for r1,r2 in zip(expected, actual) for a,b in zip(r1,r2)) < 1e-4
                   for name, actual in native), 'Browser placement/type differs from native Blender'
    bpy.data.objects.remove(crowd['probe'], do_unlink=True)
    mod = next(m for m in scatter.modifiers if m.type == 'NODES')
    mod.show_viewport = mod.show_render = True
    # Render the actual updated Blender scene, never a replacement paint plate.
    scene.render.resolution_percentage = 50
    scene.render.filepath = str(Path(args.report).parent / (scene.name + '-people.png'))
    bpy.ops.render.render(write_still=True)
    report['shots'].append({'scene': scene.name, 'agents': len(agents), 'variants': {name: sum(n == name for n,_ in native) for name in {'Person.005','Person.006'}}, 'nativeExportParity': True, 'preview': scene.render.filepath})
assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == checksum for p,checksum in hashes.items())
Path(args.report).write_text(json.dumps(report, indent=2))
print('PERSON_CROWD_VERIFIED', json.dumps(report), flush=True)
