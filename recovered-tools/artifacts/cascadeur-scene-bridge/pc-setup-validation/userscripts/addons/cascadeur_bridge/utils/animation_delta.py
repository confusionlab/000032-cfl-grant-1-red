"""Bring back Cascadeur edits relative to its initial rig conversion.

The baseline cancels native Cascadeur rigging offsets; Blender remains the master.
"""
import bpy


def apply_edits(armature, actual_path, baseline_path, frame_start, frame_end, import_fbx):
    old_action = armature.animation_data.action if armature.animation_data else None
    if old_action is None:
        raise ValueError('Keep the Blender source action active when importing Cascadeur edits.')
    context = bpy.context
    original_frame = context.scene.frame_current
    original_selection = list(context.selected_objects)
    original_active = context.view_layer.objects.active
    original_mode = original_active.mode if original_active else 'OBJECT'
    before = set(bpy.data.objects)
    original_bases = {p.name: p.matrix_basis.copy() for p in armature.pose.bones}
    old_slot = armature.animation_data.action_slot if hasattr(armature.animation_data, 'action_slot') else None
    new_action = old_action.copy()
    new_action.name = old_action.name + ' · Cascadeur'
    old_action.use_fake_user = True
    changed = 0
    samples = []
    affected = set()
    success = False
    try:
        if original_active and original_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        actual_rigs = [o for o in import_fbx(actual_path, anim_offset=frame_start, ignore_leaf_bones=False)
                       if o.type == 'ARMATURE' and o.animation_data and o.animation_data.action]
        baseline_rigs = [o for o in import_fbx(baseline_path, anim_offset=frame_start, ignore_leaf_bones=False)
                         if o.type == 'ARMATURE' and o.animation_data and o.animation_data.action]
        if len(actual_rigs) != 1 or len(baseline_rigs) != 1:
            raise ValueError('The Cascadeur return must contain exactly one animated character.')
        actual = actual_rigs[0]; baseline = baseline_rigs[0]
        names = set(actual.pose.bones.keys())
        if names != set(baseline.pose.bones.keys()) or not names.issubset(armature.pose.bones.keys()):
            raise ValueError('The Cascadeur skeleton changed; send this Blender character again first.')
        ordered = sorted(armature.pose.bones, key=lambda p: len(p.parent_recursive))
        # Capture source poses from the original action on every frame. Never sample an action
        # after adding return keys to it, including channels which were previously unanimated.
        for frame in range(int(frame_start), int(frame_end) + 1):
            armature.animation_data.action = old_action
            if old_slot is not None:
                armature.animation_data.action_slot = old_slot
            for p in armature.pose.bones:
                p.matrix_basis = original_bases[p.name]
            context.scene.frame_set(frame)
            context.view_layer.update()
            source_world = armature.matrix_world.copy()
            source_inverse = source_world.inverted_safe()
            actual_world = actual.matrix_world.copy()
            baseline_world = baseline.matrix_world.copy()
            source_pose = {p.name: p.matrix.copy() for p in armature.pose.bones}
            source_basis = {p.name: p.matrix_basis.copy() for p in armature.pose.bones}
            desired = {}
            any_edit = False
            for p in ordered:
                if p.name in names:
                    a = actual_world @ actual.pose.bones[p.name].matrix
                    b = baseline_world @ baseline.pose.bones[p.name].matrix
                    if max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4)) > 1e-5:
                        desired[p.name] = source_inverse @ (a @ b.inverted_safe()) @ source_world @ source_pose[p.name]
                        any_edit = True
                    else:
                        desired[p.name] = source_pose[p.name]
                elif p.parent:
                    # FBX can omit terminal bones. Keep their original local motion and
                    # inherit their parent's edit instead of pinning them in world space.
                    desired[p.name] = desired[p.parent.name] @ source_pose[p.parent.name].inverted_safe() @ source_pose[p.name]
                else:
                    desired[p.name] = source_pose[p.name]
            values = {}
            for p in ordered:
                if any_edit:
                    args = {'matrix': desired[p.name], 'matrix_local': p.bone.matrix_local, 'invert': True}
                    if p.parent:
                        args['parent_matrix'] = desired[p.parent.name]
                        args['parent_matrix_local'] = p.parent.bone.matrix_local
                    basis = p.bone.convert_local_to_pose(**args)
                else:
                    basis = source_basis[p.name]
                values[p.name] = basis
                if max(abs(basis[i][j]-source_basis[p.name][i][j]) for i in range(4) for j in range(4)) > 1e-5:
                    affected.add(p.name)
                    changed += 1
            samples.append((frame, values))
        armature.animation_data.action = new_action
        if hasattr(new_action, 'slots') and len(new_action.slots):
            armature.animation_data.action_slot = new_action.slots[0]
        for name in affected:
            p = armature.pose.bones[name]
            rotation_path = 'rotation_quaternion' if p.rotation_mode == 'QUATERNION' else (
                'rotation_axis_angle' if p.rotation_mode == 'AXIS_ANGLE' else 'rotation_euler')
            channels = {'location': [], rotation_path: [], 'scale': []}
            previous_rotation = None
            for frame, values in samples:
                location, rotation, scale = values[name].decompose()
                if rotation_path == 'rotation_euler':
                    rotation = rotation.to_euler(p.rotation_mode, previous_rotation) if previous_rotation else rotation.to_euler(p.rotation_mode)
                elif rotation_path == 'rotation_quaternion' and previous_rotation and rotation.dot(previous_rotation) < 0:
                    rotation.negate()
                elif rotation_path == 'rotation_axis_angle':
                    axis, angle = rotation.to_axis_angle()
                    rotation = (angle, *axis)
                previous_rotation = rotation.copy() if hasattr(rotation, 'copy') else rotation
                for channel, value in [('location', location), (rotation_path, rotation), ('scale', scale)]:
                    channels[channel].append((frame, tuple(value)))
            for channel, values in channels.items():
                path = p.path_from_id(channel)
                for index in range(len(values[0][1])):
                    if hasattr(new_action, 'fcurve_ensure_for_datablock'):
                        curve = new_action.fcurve_ensure_for_datablock(armature, path, index=index, group_name=name)
                    else:
                        curve = new_action.fcurves.find(path, index=index) or new_action.fcurves.new(path, index=index, action_group=name)
                    curve.keyframe_points.clear()
                    curve.keyframe_points.add(len(values))
                    curve.keyframe_points.foreach_set('co', [n for frame, val in values for n in (frame, val[index])])
                    for point in curve.keyframe_points:
                        point.interpolation = 'LINEAR'
                    curve.update()
        armature.animation_data.action = new_action
        if hasattr(new_action, 'slots') and len(new_action.slots):
            armature.animation_data.action_slot = new_action.slots[0]
        success = True
        return {'action': new_action.name, 'changed_bone_frames': changed}
    finally:
        if not success:
            armature.animation_data.action = old_action
            if old_slot is not None:
                armature.animation_data.action_slot = old_slot
            bpy.data.actions.remove(new_action)
        for obj in set(bpy.data.objects) - before:
            bpy.data.objects.remove(obj, do_unlink=True)
        for p in armature.pose.bones:
            p.matrix_basis = original_bases[p.name]
        context.scene.frame_set(original_frame)
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in original_selection:
            obj.select_set(True)
        context.view_layer.objects.active = original_active
        if original_active and original_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=original_mode)
