# SPDX-License-Identifier: GPL-3.0-or-later
"""Absolute, repeatable return to the same active actions, with disk rollback."""
from pathlib import Path
import time

import bpy
from mathutils import Matrix
import numpy as np
from .storage import bone_name


def _curves(action, rig):
    if hasattr(action, 'layers'):
        slot = rig.animation_data.action_slot
        return [curve for layer in action.layers for strip in layer.strips
                if strip.type == 'KEYFRAME' for bag in strip.channelbags
                if slot and bag.slot_handle == slot.handle for curve in bag.fcurves]
    return list(action.fcurves)


def _import(path, start):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True, anim_offset=start,
                             ignore_leaf_bones=False, automatic_bone_orientation=False)
    return [o for o in set(bpy.data.objects) - before if o.type == 'ARMATURE']


def _find(rigs, names):
    matches = [rig for rig in rigs if set(names).issubset(rig.pose.bones.keys())]
    if len(matches) != 1:
        raise ValueError('The returned skeleton does not match this shot. Export the scene again.')
    return matches[0]


def apply_return(scene, metadata, actual_path):
    start, end = metadata['frame_start'], metadata['frame_end']
    if (scene.frame_start, scene.frame_end) != (start, end):
        raise ValueError('The shot frame range changed. Export this scene again first.')
    if abs(scene.render.fps / scene.render.fps_base - metadata['fps']) > 1e-5:
        raise ValueError('The shot frame rate changed. Export this scene again first.')
    targets = []
    for info in metadata['characters']:
        rig = scene.objects.get(info['name'])
        if rig is None or rig.type != 'ARMATURE' or set(rig.data.bones.keys()) != set(info['bones']):
            raise ValueError('A source character changed. Export this scene again first.')
        if rig.library or any(p.constraints for p in rig.pose.bones):
            raise ValueError(rig.name + ': the source rig is not an editable FK rig.')
        anim = rig.animation_data
        if anim and any(not track.mute for track in anim.nla_tracks):
            raise ValueError(rig.name + ': mute NLA tracks before importing onto the timeline.')
        if anim and anim.action:
            if anim.action.library:
                raise ValueError(rig.name + ': make the timeline action local first.')
            if any(o != rig and o.animation_data and o.animation_data.action == anim.action
                   for o in bpy.data.objects):
                raise ValueError(rig.name + ': the active action is shared. Make it single-user first.')
        targets.append((rig, info))
    context = bpy.context
    window = context.window
    old_scene = window.scene
    old_active = context.view_layer.objects.active
    old_selection = list(context.selected_objects)
    old_mode = old_active.mode if old_active else 'OBJECT'
    old_frame, old_subframe = scene.frame_current, scene.frame_subframe
    before = {key: set(getattr(bpy.data, key)) for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions', 'materials', 'images')}
    original_bases = {rig: {p.name: p.matrix_basis.copy() for p in rig.pose.bones} for rig, _ in targets}
    plans = []
    source = np.load(Path(metadata['transfer']) / 'source.npz')
    touched = set()
    try:
        if old_active and old_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        window.scene = scene
        actuals = _import(actual_path, start)
        baselines = _import(metadata['baseline_file'], start)
        # Validate and calculate EVERY character before modifying any source action.
        for index, (rig, info) in enumerate(targets):
            names = info['bones']
            remote_names = [bone_name(info['prefix'], name) for name in names]
            actual = _find(actuals, remote_names)
            baseline = _find(baselines, remote_names)
            ordered = sorted(rig.pose.bones, key=lambda p: len(p.parent_recursive))
            frames = []
            previous = {}
            for sample_index, frame in enumerate(range(start, end+1)):
                scene.frame_set(frame)
                context.view_layer.update()
                source_world = Matrix(source['world_' + str(index)][sample_index].tolist())
                source_pose = dict(zip(names, (Matrix(m.tolist()) for m in source['pose_' + str(index)][sample_index])))
                desired = {}
                values = {}
                for bone in ordered:
                    remote = bone_name(info['prefix'], bone.name)
                    a = actual.matrix_world @ actual.pose.bones[remote].matrix
                    b = baseline.matrix_world @ baseline.pose.bones[remote].matrix
                    delta = a @ b.inverted_safe()
                    desired[bone.name] = rig.matrix_world.inverted_safe() @ delta @ source_world @ source_pose[bone.name]
                    args = {'matrix': desired[bone.name], 'matrix_local': bone.bone.matrix_local, 'invert': True}
                    if bone.parent:
                        args.update(parent_matrix=desired[bone.parent.name], parent_matrix_local=bone.parent.bone.matrix_local)
                    basis = bone.bone.convert_local_to_pose(**args)
                    loc, rot, scale = basis.decompose()
                    channel = 'rotation_quaternion'
                    if bone.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'}:
                        channel = 'rotation_euler'
                        rot = rot.to_euler(bone.rotation_mode, previous[bone.name]) if bone.name in previous else rot.to_euler(bone.rotation_mode)
                    elif bone.rotation_mode == 'AXIS_ANGLE':
                        channel = 'rotation_axis_angle'
                        axis, angle = rot.to_axis_angle()
                        rot = (angle, *axis)
                    elif bone.name in previous and rot.dot(previous[bone.name]) < 0:
                        rot.negate()
                    previous[bone.name] = rot.copy() if hasattr(rot, 'copy') else rot
                    values[bone.name] = {'location': tuple(loc), channel: tuple(rot), 'scale': tuple(scale)}
                frames.append((frame, values))
            plans.append((rig, frames))
        actions = {rig.animation_data.action for rig, _ in targets if rig.animation_data and rig.animation_data.action}
        backup_dir = Path(metadata['folder']) / 'Backups'
        backup_dir.mkdir(exist_ok=True)
        backup_path = backup_dir / ('Blender actions-' + str(time.time_ns()) + '.blend')
        if actions:
            bpy.data.libraries.write(str(backup_path), actions, fake_user=True)
        for rig, frames in plans:
            rig.animation_data_create()
            action = rig.animation_data.action
            if action is None:
                action = bpy.data.actions.new(rig.name + ' · Pose')
                rig.animation_data.action = action
                # Only a rig with no animation needs its first timeline action.
                touched.add(action)
            else:
                touched.add(action)
            # Create the channels/slot once. Calling keyframe_insert per sample
            # repeatedly evaluates a large production scene and looks hung.
            first_frame, first_values = frames[0]
            for name, channels in first_values.items():
                bone = rig.pose.bones[name]
                for channel, value in channels.items():
                    setattr(bone, channel, value)
                    bone.keyframe_insert(channel, frame=first_frame, group=name)
            # Replace pose channels only inside the transfer interval. Preserve other keys.
            paths = {p.path_from_id(channel) for p in rig.pose.bones
                     for channel in ('location', 'rotation_quaternion', 'rotation_euler', 'rotation_axis_angle', 'scale')}
            curves = _curves(action, rig)
            for curve in curves:
                if curve.data_path in paths:
                    if all(start <= point.co.x <= end for point in curve.keyframe_points):
                        curve.keyframe_points.clear()
                    else:
                        for point in reversed(list(curve.keyframe_points)):
                            if start <= point.co.x <= end:
                                curve.keyframe_points.remove(point, fast=True)
            by_channel = {(c.data_path, c.array_index): c for c in curves}
            for name, channels in first_values.items():
                bone = rig.pose.bones[name]
                for channel, value in channels.items():
                    for component in range(len(value)):
                        curve = by_channel[(bone.path_from_id(channel), component)]
                        points = curve.keyframe_points
                        retained = len(points)
                        coordinates = np.empty((retained + len(frames), 2), dtype=np.float32)
                        if retained:
                            points.foreach_get('co', coordinates[:retained].reshape(-1))
                        coordinates[retained:] = [(frame, values[name][channel][component])
                                                  for frame, values in frames]
                        points.add(len(frames))
                        points.foreach_set('co', coordinates.reshape(-1))
                        for index in range(retained, len(points)):
                            points[index].interpolation = 'LINEAR'
                        curve.update()
            for curve in curves:
                if curve.data_path in paths:
                    curve.update()
        return {'characters': len(plans), 'backup': str(backup_path) if actions else None}
    finally:
        source.close()
        for rig, bases in original_bases.items():
            for bone in rig.pose.bones:
                bone.matrix_basis = bases[bone.name]
        for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions', 'materials', 'images'):
            collection = getattr(bpy.data, key)
            for item in set(collection) - before[key] - touched:
                collection.remove(item, do_unlink=True)
        scene.frame_set(old_frame, subframe=old_subframe)
        window.scene = old_scene
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in old_selection:
            obj.select_set(True)
        context.view_layer.objects.active = old_active
        if old_active and old_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=old_mode)
