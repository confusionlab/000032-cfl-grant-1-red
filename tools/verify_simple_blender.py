"""Exercise the saved authoring file in isolation. Never saves the input file."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simple_blender_tools as helpers

parser = argparse.ArgumentParser()
parser.add_argument('--file', required=True)
parser.add_argument('--report', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
path = Path(args.file).resolve()
report_path = Path(args.report).resolve()
report_path.parent.mkdir(parents=True, exist_ok=True)
checksum = hashlib.sha256(path.read_bytes()).hexdigest()
bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False)
checks = []


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    checks.append(message)
    print('PASS', message, flush=True)


shots = sorted([s for s in bpy.data.scenes if s.get('sb_shot')], key=lambda s: s.name)
check(len(shots) == 3, 'Three independent shot scenes exist')
check(not bpy.data.libraries, 'Saved file is self-contained without external libraries')
check(set(bpy.data.workspaces.keys()) == {'Animate', 'Edit', 'Assets', 'Tools'}, 'Four focused authoring workspaces exist')
check(bpy.data.texts.get('START HERE') is not None, 'In-file editing instructions exist')
check(bpy.data.texts['Simple Blender Tools.py'].as_string().startswith('"""File-local helpers for Simple Blender'), 'Original embedded helpers are retained; the launcher loads updated file-local tools')
helpers.register()
helpers.register()
check(bool(bpy.ops.simple_blender.sync_assets.get_rna_type()), 'File-local tools can be reloaded without duplicate-registration errors')
strips = list(bpy.data.scenes[helpers.EDIT_SCENE].sequence_editor.strips)
check([(s.frame_final_start, s.frame_final_end) for s in strips] == [(1, 121), (121, 241), (241, 361)], 'Master edit has three contiguous 120-frame Scene Strips')
check(all(s.scene_input == 'CAMERA' and s.scene in shots for s in strips), 'Master edit references the actual shot scenes and cameras')
check(all(s.render.fps == 24 and s.render.resolution_x == 1920 and s.render.resolution_y == 1080 for s in bpy.data.scenes), 'All scenes share 24 fps and 1920 x 1080 output')
check(not any(o.name.startswith(('Paint.', 'PAINTFILTER', 'CustomPaint.Guide')) for o in bpy.data.objects), 'No old paint objects or managed guides are included')
human_mesh = bpy.data.objects['Human.Body'].data
human_skeleton = bpy.data.objects['Human.Rig'].data
bodies = [o for o in bpy.data.objects if o.type == 'MESH' and o.data == human_mesh]
rigs = [o for o in bpy.data.objects if o.type == 'ARMATURE' and o.data == human_skeleton]
check(len(bodies) == 10 and len(rigs) == 10, 'Both main characters and crowd prototype share the real Human mesh and skeleton')
for scene in shots:
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.data == human_mesh:
            deform = next(m for m in obj.modifiers if m.type == 'ARMATURE')
            check(deform.object in list(scene.objects), scene.name + ': each body deforms with its own shot rig')
check(len({o.animation_data.action for scene in shots for o in scene.objects if o.type == 'ARMATURE'}) == 6, 'All six main-character pose Actions are independent')
for scene in shots:
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    for collection in bpy.data.collections:
        if not collection.get('sb_instance') or collection.get('sb_handle') not in list(scene.objects):
            continue
        handle = collection['sb_handle']
        for obj in collection.objects:
            if obj.get('sb_source_id') in {'red.empty', 'black.empty', 'crowd.scatter', 'ground.mesh'}:
                check((obj.matrix_world.translation-handle.matrix_world.translation).length < 1e-5, scene.name + ': ' + obj.get('sb_source_id') + ' starts exactly at its placement control')

render_info = []
for scene in shots:
    bpy.context.window.scene = scene
    scene.frame_set(1)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    scatter = next(o for o in scene.objects if o.get('sb_source_id') == 'crowd.scatter')
    evaluated = scatter.evaluated_get(dg)
    mesh = evaluated.to_mesh()
    count = len(mesh.vertices)
    instances = [i for i in dg.object_instances if i.is_instance and i.parent and i.parent.original == scatter and i.object.type == 'MESH']
    check(count == 0 and len(instances) > 0, scene.name + ': surface crowd stays instanced without realized character vertices')
    evaluated.to_mesh_clear()
    output = report_path.parent / (scene.name + '-source-preview.png')
    scene.render.resolution_percentage = 40
    scene.render.filepath = str(output)
    bpy.ops.render.render(write_still=True)
    render_info.append({'scene': scene.name, 'crowdVertices': count, 'crowdInstances': len(instances), 'preview': str(output)})

# Shared geometry mutation reaches all users immediately; restore before the
# independent-pose / refresh tests. These edits exist only in this process.
original_position = human_mesh.vertices[0].co.copy()
human_mesh.vertices[0].co.x += 0.125
human_mesh.update()
check(all(abs(o.data.vertices[0].co.x - original_position.x - 0.125) < 1e-5 for o in bodies), 'Editing the master mesh changes both characters and the crowd in every shot')
human_mesh.vertices[0].co = original_position
human_mesh.update()
red_material = bpy.data.objects['Red.Body'].material_slots[0].material
red_bodies = [o for o in bodies if o.material_slots[0].material == red_material]
material_color = red_material.diffuse_color[:]
red_material.diffuse_color[0] = 0.321
check(len(red_bodies) == 4 and all(abs(o.material_slots[0].material.diffuse_color[0] - 0.321) < 1e-5 for o in red_bodies), 'Editing the shared Red material propagates to every Red instance')
red_material.diffuse_color = material_color
bpy.context.window.scene = bpy.data.scenes[helpers.ASSET_SCENE]
master_rig = bpy.data.objects['Human.Rig']
bpy.context.view_layer.objects.active = master_rig
master_rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
rest_bone = master_rig.data.edit_bones[0]
bone_name = rest_bone.name
original_tail = rest_bone.tail.copy()
rest_bone.tail.z += 0.0125
bpy.ops.object.mode_set(mode='OBJECT')
check(all(abs(o.data.bones[bone_name].tail_local.z - original_tail.z - 0.0125) < 1e-5 for o in rigs), 'Compatible rest-rig edits propagate to every character and crowd rig')
bpy.ops.object.mode_set(mode='EDIT')
master_rig.data.edit_bones[bone_name].tail = original_tail
bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.window.scene = shots[0]

source_scatter = bpy.data.objects['Crowd.Scatter'].modifiers['Crowd Controls']
population = next(s.identifier for s in source_scatter.node_group.interface.items_tree if s.name == 'Population')
shot_scatter = [next(o for o in scene.objects if o.get('sb_source_id') == 'crowd.scatter').modifiers['Crowd Controls'] for scene in shots]
getattr(shot_scatter[0].properties.inputs, population).value = 12
getattr(source_scatter.properties.inputs, population).value = 24
helpers.sync_instances()
check([getattr(m.properties.inputs, population).value for m in shot_scatter] == [12, 24, 24], 'Shared crowd defaults propagate while deliberate shot overrides are preserved')

first = next(o for o in shots[0].objects if o.type == 'ARMATURE' and '.Red.' in o.name)
second = next(o for o in shots[1].objects if o.type == 'ARMATURE' and '.Red.' in o.name)
bone = first.pose.bones[0]
other = second.pose.bones[bone.name]
other_matrix = other.matrix_basis.copy()
bone.rotation_mode = 'XYZ'
bone.rotation_euler.z += 0.25
bone.keyframe_insert(data_path='rotation_euler', frame=1)
pose_matrix = bone.matrix_basis.copy()
action = first.animation_data.action
check(other.matrix_basis == other_matrix and action != second.animation_data.action, 'Keyframing a shot pose leaves the other shot unchanged')
helpers.sync_instances()
check(first.animation_data.action == action and bone.matrix_basis == pose_matrix, 'Asset refresh preserves existing shot poses and animation Actions')

red = bpy.data.collections['Asset.Red']
mesh = bpy.data.meshes.new('QA.Accessory')
mesh.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
accessory = bpy.data.objects.new('QA.Accessory', mesh)
accessory['sb_id'] = 'qa.accessory'
accessory.parent = bpy.data.objects['Red.Rig']
red.objects.link(accessory)
helpers.sync_instances()
accessory_instances = [o for scene in shots for o in scene.objects if o.get('sb_source_id') == 'qa.accessory']
check(len(accessory_instances) == 3 and all(o.data == mesh and o.parent in list(scene.objects) for scene in shots for o in scene.objects if o.get('sb_source_id') == 'qa.accessory'), 'Adding a master accessory refreshes correctly into every shot')
bpy.data.objects.remove(accessory, do_unlink=True)
helpers.sync_instances()
check(not any(o.get('sb_source_id') == 'qa.accessory' for o in bpy.data.objects), 'Removing a master accessory removes its instances safely')

# Rest bone edits use one shared armature datablock without changing the per-shot
# pose/action distinction. Compatible bones are checked by data identity above.
first_scene = shots[0]
bpy.context.window.scene = first_scene
new_scene = helpers.duplicate_shot(first_scene)
check(new_scene.name.startswith('SH040') and new_scene.camera != first_scene.camera, 'New-shot helper creates an independent shot and camera')
check(new_scene.camera.data != first_scene.camera.data, 'Duplicated shot has independent camera lens settings')
new_rig = next(o for o in new_scene.objects if o.type == 'ARMATURE' and '.Red.' in o.name)
check(new_rig.data == first.data and new_rig.animation_data.action != first.animation_data.action, 'Duplicated shot shares its asset rig but owns its animation')
new_body = next(o for o in new_scene.objects if o.type == 'MESH' and '.Red.' in o.name)
check(next(m for m in new_body.modifiers if m.type == 'ARMATURE').object == new_rig, 'Duplicated-shot deformation is remapped to its own rig')
check(len(bpy.data.scenes[helpers.EDIT_SCENE].sequence_editor.strips) == 4, 'New shot is appended to the master edit')
helpers.sync_instances()
check(new_rig.animation_data.action != first.animation_data.action, 'Refresh keeps duplicated-shot animation independent')
check(hashlib.sha256(path.read_bytes()).hexdigest() == checksum, 'Verification never modified or saved the authoring file')

provenance = json.loads((path.parent / 'source-provenance.json').read_text())
for rel, digest in provenance['sourceHashes'].items():
    check(hashlib.sha256((Path(provenance['sourceRoot']) / rel).read_bytes()).hexdigest() == digest, 'Original source preserved: ' + rel)
report_path.write_text(json.dumps({'file': str(path), 'sha256': checksum, 'checks': checks, 'renders': render_info, 'status': 'passed', 'verification': 'Native Blender authoring/source previews; not three.js paint output'}, indent=2))
print('SIMPLE_BLENDER_VERIFIED', str(report_path), flush=True)
