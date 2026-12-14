"""Repair the shared Simple Blender character; keep source files and poses intact.

CLI writes a new output only. The repair function can also run as an explicit
undoable operator in the open Simple Blender authoring session.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

PREFIX = 'mixamorig:'
REVISION = 'simple-character-legs/1'


def smooth(a, b, x):
    t = max(0., min(1., (x-a)/(b-a)))
    return t*t*(3-2*t)


def repair():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import simple_blender_tools as helpers
    base = bpy.data.collections['Asset.Human']
    body, rig = bpy.data.objects['Human.Body'], bpy.data.objects['Human.Rig']
    if rig.data.get('sb_rig_revision') == REVISION:
        helpers.sync_instances()
        return {'revision': REVISION, 'alreadyRepaired': True}
    mesh_users = [o for o in bpy.data.objects if o.type == 'MESH' and o.data == body.data]
    schema = [g.name for g in body.vertex_groups]
    if any([g.name for g in o.vertex_groups] != schema for o in mesh_users):
        raise ValueError('Shared mesh users have incompatible weight group layouts; repair requires an explicit remap')
    previous_scene = bpy.context.window.scene
    previous_active = bpy.context.view_layer.objects.active
    previous_selected = list(bpy.context.selected_objects)
    bpy.context.window.scene = bpy.data.scenes['01_ASSETS']
    rig_was_hidden = rig.hide_get()
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    rig.hide_set(False)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    if bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    # Preserve Mixamo bone names, hierarchy, rolls and all pose/action channels.
    # Fit the actual 1.8 m source mesh: knees at the existing joint height,
    # ankles inside the boot collars, toe pivots at the sole/forefoot.
    bpy.ops.object.mode_set(mode='EDIT')
    for side, sign in [('Left', 1), ('Right', -1)]:
        points = [(sign*.08856, -.012, .78742188),
                  (sign*.095, -.018, .44823483),
                  (sign*.105, -.005, .085),
                  (sign*.105, -.120, .025),
                  (sign*.105, -.165, .020),
                  (sign*.105, -.178, .020)]
        for i, suffix in enumerate(['UpLeg','Leg','Foot','ToeBase','Toe_End']):
            bone = rig.data.edit_bones[PREFIX+side+suffix]
            bone.head, bone.tail = points[i], points[i+1]
    bpy.ops.object.mode_set(mode='OBJECT')
    # Identify the original disconnected boot/calf pieces, so the left boot
    # can never be driven by the right leg (or vice versa).
    adjacency = [[] for _ in body.data.vertices]
    for edge in body.data.edges:
        a,b = edge.vertices
        adjacency[a].append(b); adjacency[b].append(a)
    lower = set(); seen = set()
    for index in range(len(adjacency)):
        if index in seen:
            continue
        stack = [index]; seen.add(index); component = []
        while stack:
            current = stack.pop(); component.append(current)
            for neighbor in adjacency[current]:
                if neighbor not in seen:
                    seen.add(neighbor); stack.append(neighbor)
        coords = [body.data.vertices[i].co for i in component]
        if min(v.z for v in coords) < .01 and max(v.z for v in coords) < .60:
            lower.update(component)
    groups = {g.name:g for g in body.vertex_groups}
    deform = {b.name for b in rig.data.bones if b.use_deform}
    leg_names = {PREFIX+s+b for s in ['Left','Right'] for b in ['UpLeg','Leg','Foot','ToeBase','Toe_End']}
    for name in leg_names | {PREFIX+'Hips'}:
        if name not in groups:
            body.vertex_groups.new(name=name)
    groups = {g.name:g for g in body.vertex_groups}
    changed = 0
    for vertex in body.data.vertices:
        x,y,z = vertex.co
        if z >= .95:
            continue
        existing = {schema[g.group]:g.weight for g in vertex.groups if g.group < len(schema)}
        weights = {}
        if vertex.index in lower:
            sides = [('Left' if x > 0 else 'Right', 1.)]
        else:
            left = smooth(-.035,.035,x)
            sides = [('Left',left),('Right',1-left)]
        for side, amount in sides:
            if vertex.index in lower:
                shin = 1-smooth(.395,.505,z)
                foot = 1-smooth(.055,.125,z)
                toe = (1-smooth(-.14,-.075,y)) * (1-smooth(.045,.08,z))
                values = {'UpLeg':1-shin, 'Leg':shin*(1-foot), 'Foot':shin*foot*(1-toe), 'ToeBase':shin*foot*toe}
            else:
                # Coat/upper leg pieces follow thighs, never ankle/toe bones.
                hips = smooth(.70,.86,z)
                values = {'UpLeg':1-hips}
                weights[PREFIX+'Hips'] = weights.get(PREFIX+'Hips',0) + amount*hips
            for suffix, weight in values.items():
                weights[PREFIX+side+suffix] = amount*weight
        blend = smooth(.84,.95,z)
        if blend:
            for name in weights:
                weights[name] *= 1-blend
            valid = {n:w for n,w in existing.items() if n in deform and n not in leg_names}
            total = sum(valid.values())
            if total:
                for name,w in valid.items():
                    weights[name] = weights.get(name,0) + blend*w/total
            else:
                weights[PREFIX+'Hips'] = weights.get(PREFIX+'Hips',0) + blend
        total = sum(weights.values())
        # Capture integer indices before removals: Blender's RNA element
        # wrappers refer to a deform array that shrinks during each removal.
        for group_index in [membership.group for membership in vertex.groups]:
            body.vertex_groups[group_index].remove([vertex.index])
        for name,weight in weights.items():
            if weight > 1e-8:
                groups[name].add([vertex.index], weight/total, 'REPLACE')
        changed += 1
    # Newly added canonical groups occupy the same slots on every shared user.
    for obj in mesh_users:
        while len(obj.vertex_groups) < len(body.vertex_groups):
            obj.vertex_groups.new(name=body.vertex_groups[len(obj.vertex_groups)].name)
    for label in ['Red','Black','Crowd.Character']:
        variant = bpy.data.collections['Asset.'+label]
        variant['sb_base_asset'] = base
        variant['sb_variant_material'] = bpy.data.objects[label+'.Body'].material_slots[0].material
        variant['sb_variant_role'] = 2 if label == 'Red' else 3
        for suffix in ['Root','Rig','Body']:
            bpy.data.objects[label+'.'+suffix]['sb_base_object'] = bpy.data.objects['Human.'+suffix]
    for obj in mesh_users:
        modifier = next(m for m in obj.modifiers if m.type == 'ARMATURE')
        modifier.use_deform_preserve_volume = True
    # Preserve manual part placement from this live authoring snapshot, including
    # crowd staging that predates its explicit local-transform flag.
    for instance in bpy.data.collections:
        if not instance.get('sb_instance'):
            continue
        asset = instance.get('sb_asset')
        originals = list(asset.all_objects)
        for obj in instance.objects:
            original = obj.get('sb_asset_object')
            if not original or obj.get('sb_local_transform'):
                continue
            expected = original.matrix_basis.copy()
            if original.parent not in originals:
                parent = original.parent
                while parent:
                    expected = parent.matrix_basis @ expected
                    parent = parent.parent
                expected = Matrix.Translation(-asset.instance_offset) @ expected
            if max(abs(a-b) for r1,r2 in zip(expected,obj.matrix_basis) for a,b in zip(r1,r2)) > 1e-5:
                obj['sb_local_transform'] = True
    rig.data['sb_rig_revision'] = REVISION
    rig.data['sb_rig_standard'] = 'Mixamo humanoid (65-bone FK skeleton)'
    rig.data['sb_marionette_rig_docs'] = 'https://animatica.ai/marionette/docs/your-rig'
    body.data['sb_rig_revision'] = REVISION
    helpers.sync_instances()
    note = bpy.data.texts.get('MAIN CHARACTER · Shared Base') or bpy.data.texts.new('MAIN CHARACTER · Shared Base')
    note.clear()
    note.write('Asset.Human is the editable main-character base.\n'
               'Standard: Mixamo humanoid, 65 bones, original names and hierarchy, plain FK.\n'
               'Marionette documents support for Mixamo skeletons directly; no custom control layer is added.\n'
               'Red and Black inherit its mesh, weights, skeleton and modifier construction.\n'
               'Use Refresh All Asset Instances after modifier/group-layout changes.\n'
               'Mesh Edit Mode, weight painting and armature Edit Mode changes share immediately.\n'
               'Red/Black keep their own materials; shot rigs keep independent Actions and poses.\n'
               'Leg joints are fitted symmetrically to the original calf/boot geometry.\n'
               'Lower-leg weights are normalized and isolated by side, with smooth knee/ankle transitions.\n')
    rig.hide_set(rig_was_hidden)
    bpy.context.window.scene = previous_scene
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj in previous_selected)
    if previous_active and previous_active.name in bpy.context.view_layer.objects:
        bpy.context.view_layer.objects.active = previous_active
    bpy.context.view_layer.update()
    return {'revision':REVISION,'weightedVertices':changed,'lowerLegVertices':len(lower), 'meshUsers':len(mesh_users)}


class SB_OT_RepairMainRig(bpy.types.Operator):
    bl_idname = 'simple_blender.repair_main_rig'
    bl_label = 'Repair Shared Main Character Rig'
    bl_options = {'REGISTER','UNDO'}

    def execute(self, context):
        self.report({'INFO'}, str(repair()))
        return {'FINISHED'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',required=True)
    parser.add_argument('--output',required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    source,output = Path(args.source).resolve(),Path(args.output).resolve()
    if output.exists() or source == output:
        raise ValueError('Repair requires a new output path')
    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(source),use_scripts=False)
    result = repair()
    bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=True)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == checksum
    output.with_suffix('.rig-repair.json').write_text(json.dumps(result,indent=2))
    print('MAIN_RIG_REPAIRED',json.dumps(result),flush=True)


if __name__ == '__main__':
    main()
