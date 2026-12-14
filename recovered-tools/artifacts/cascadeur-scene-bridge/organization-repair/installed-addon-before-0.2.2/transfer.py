# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake disposable export rigs; never rename or transform the artist's rigs."""
from pathlib import Path
import time

import bpy
import numpy as np

from .storage import bone_name, excluded, prefix, scene_paths


def _authored_keys(owner, scene):
    """Keep authoring markers separate from the per-frame transfer samples."""
    from .return_animation import _curves
    bones = {bone.path_from_id(): bone.name for bone in owner.pose.bones} if owner.type == 'ARMATURE' else {}
    bone_keys = {name: set() for name in bones.values()}
    object_keys = set()
    current = owner
    while current:
        holders = [current]
        if current.type == 'CAMERA':
            holders.append(current.data)
        for holder in holders:
            if not holder.animation_data or not holder.animation_data.action:
                continue
            for curve in _curves(holder.animation_data.action, holder):
                path = curve.data_path.split('].', 1)[0] + ']' if curve.data_path.startswith('pose.bones[') else ''
                name = bones.get(path) if holder == owner else None
                keys = bone_keys[name] if name else object_keys
                keys.update(int(round(point.co.x-scene.frame_start)) for point in curve.keyframe_points
                            if scene.frame_start <= point.co.x <= scene.frame_end)
        current = current.parent
    return {'object_keys': sorted(object_keys), 'bone_keys': {name: sorted(keys) for name, keys in bone_keys.items()}}


def characters(scene):
    result = []
    for rig in sorted(scene.objects, key=lambda o: o.name):
        if rig.type != 'ARMATURE' or rig.hide_render:
            continue
        meshes = [o for o in scene.objects if o.type == 'MESH' and not o.hide_render
                  and o.find_armature() == rig]
        if not meshes:
            continue
        if any(p.constraints for p in rig.pose.bones):
            raise ValueError(rig.name + ': bone constraints require a deform-rig bake first.')
        if rig.animation_data and any(not t.mute for t in rig.animation_data.nla_tracks):
            raise ValueError(rig.name + ': mute NLA tracks before using timeline overwrite.')
        if any(len(prefix(rig.name) + b.name) > 63 for b in rig.data.bones):
            raise ValueError(rig.name + ': bone names are too long for a safe round trip.')
        if len({bone_name('', b.name) for b in rig.data.bones}) != len(rig.data.bones):
            raise ValueError(rig.name + ': bone names collide after removing namespace separators.')
        result.append((rig, meshes))
    return result


def _export(path, animated):
    bpy.ops.export_scene.fbx(
        filepath=str(path), use_selection=True, object_types={'ARMATURE', 'MESH', 'CAMERA'},
        axis_forward='-Z', axis_up='Y', global_scale=1,
        apply_unit_scale=True, bake_space_transform=False,
        primary_bone_axis='Y', secondary_bone_axis='X',
        use_armature_deform_only=False, add_leaf_bones=False,
        use_mesh_modifiers=False, bake_anim=animated,
        bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False,
        bake_anim_simplify_factor=0, path_mode='AUTO',
    )


def prepare_scene(scene):
    if excluded(scene.name):
        raise ValueError('Assets and Edit scenes are excluded.')
    rigs = characters(scene)
    if not rigs:
        raise ValueError(scene.name + ': no skinned characters found.')
    folder, working = scene_paths(bpy.data.filepath, scene.name)
    # A unique staging directory leaves the previous successful transfer usable on failure.
    staging = folder / 'Transfers' / str(time.time_ns())
    staging.mkdir(parents=True, exist_ok=True)
    context = bpy.context
    window = context.window
    old_scene = window.scene
    old_frame, old_subframe = scene.frame_current, scene.frame_subframe
    old_active = context.view_layer.objects.active
    old_mode = old_active.mode if old_active else 'OBJECT'
    old_selection = list(context.selected_objects)
    before = {key: set(getattr(bpy.data, key)) for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions')}
    scratch = None
    try:
        if old_active and old_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        window.scene = scene
        scene.frame_set(scene.frame_start)
        context.view_layer.update()
        scratch = bpy.data.scenes.new('Cascadeur · temporary export')
        scratch.render.fps = scene.render.fps
        scratch.render.fps_base = scene.render.fps_base
        for name in ('resolution_x', 'resolution_y', 'resolution_percentage', 'pixel_aspect_x', 'pixel_aspect_y'):
            setattr(scratch.render, name, getattr(scene.render, name))
        scratch.unit_settings.system = scene.unit_settings.system
        scratch.unit_settings.scale_length = scene.unit_settings.scale_length
        scratch.frame_start, scratch.frame_end = scene.frame_start, scene.frame_end
        copies = []
        infos = []
        samples = {}
        cameras = []
        camera_layouts = {}
        for camera in sorted(scene.objects, key=lambda o: o.name):
            if camera.type != 'CAMERA' or (camera.hide_render and camera != scene.camera):
                continue
            if camera.data.type != 'PERSP':
                raise ValueError(camera.name + ': Cascadeur camera transfer currently requires a perspective camera.')
            clone = camera.copy()
            clone.data = camera.data.copy()
            clone.animation_data_clear()
            clone.data.animation_data_clear()
            clone.constraints.clear()
            clone.parent = None
            clone.name = prefix('camera:' + scene.name + '/' + camera.name) + camera.name[-45:]
            clone.hide_viewport = clone.hide_render = False
            clone.rotation_mode = 'QUATERNION'
            scratch.collection.objects.link(clone)
            cameras.append((camera, clone))
            camera_layouts[camera.name] = dict(_authored_keys(camera, scene), motion_end=0)
            if camera == scene.camera:
                scratch.camera = clone
        for index, (rig, meshes) in enumerate(rigs):
            names = list(rig.data.bones.keys())
            tag = prefix(rig.name)
            clone = rig.copy()
            clone.data = rig.data.copy()
            clone.animation_data_clear()
            clone.constraints.clear()
            clone.parent = None
            clone.matrix_world = rig.matrix_world.copy()
            clone.name = tag + 'Rig'
            clone.hide_viewport = clone.hide_render = False
            scratch.collection.objects.link(clone)
            for bone in clone.data.bones:
                bone.name = bone_name(tag, bone.name)
            for mesh in meshes:
                duplicate = mesh.copy()
                duplicate.data = mesh.data.copy()
                duplicate.animation_data_clear()
                duplicate.constraints.clear()
                duplicate.parent = None
                duplicate.matrix_world = mesh.matrix_world.copy()
                duplicate.hide_viewport = duplicate.hide_render = False
                duplicate.name = tag + mesh.name[-40:]
                for group in duplicate.vertex_groups:
                    if group.name in names:
                        group.name = bone_name(tag, group.name)
                for modifier in duplicate.modifiers:
                    if modifier.type == 'ARMATURE':
                        modifier.object = clone
                scratch.collection.objects.link(duplicate)
            copies.append((rig, clone, names))
            infos.append({'name': rig.name, 'prefix': tag, 'bones': names,
                          'action': rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else None,
                          **_authored_keys(rig, scene)})
            samples['pose_' + str(index)] = np.empty((scene.frame_end-scene.frame_start+1, len(names), 4, 4), dtype=np.float32)
            samples['world_' + str(index)] = np.empty((scene.frame_end-scene.frame_start+1, 4, 4), dtype=np.float32)
        # Sample the original evaluated scene; only the temporary copies receive keys.
        previous_cameras = {}
        for sample_index, frame in enumerate(range(scene.frame_start, scene.frame_end+1)):
            scene.frame_set(frame)
            context.view_layer.update()
            depsgraph = context.evaluated_depsgraph_get()
            for camera, clone in cameras:
                evaluated = camera.evaluated_get(depsgraph)
                current_camera = np.concatenate((np.array(evaluated.matrix_world).ravel(),
                                                 [evaluated.data.lens, evaluated.data.sensor_width, evaluated.data.sensor_height,
                                                  evaluated.data.shift_x, evaluated.data.shift_y]))
                if camera.name in previous_cameras and np.max(np.abs(current_camera-previous_cameras[camera.name])) > 1e-5:
                    camera_layouts[camera.name]['motion_end'] = sample_index
                previous_cameras[camera.name] = current_camera
                clone.matrix_world = evaluated.matrix_world.copy()
                for channel in ('location', 'rotation_quaternion', 'scale'):
                    clone.keyframe_insert(channel, frame=frame)
                for channel in ('lens', 'sensor_width', 'sensor_height', 'shift_x', 'shift_y', 'clip_start', 'clip_end'):
                    setattr(clone.data, channel, getattr(evaluated.data, channel))
                    clone.data.keyframe_insert(channel, frame=frame)
            for index, (rig, clone, names) in enumerate(copies):
                samples['world_' + str(index)][sample_index] = np.array(rig.matrix_world)
                samples['pose_' + str(index)][sample_index] = np.array([rig.pose.bones[n].matrix for n in names])
                clone.matrix_world = rig.matrix_world.copy()
                clone.rotation_mode = 'QUATERNION'
                for channel in ('location', 'rotation_quaternion', 'scale'):
                    clone.keyframe_insert(channel, frame=frame)
                for name in names:
                    source = rig.pose.bones[name]
                    target = clone.pose.bones[bone_name(prefix(rig.name), name)]
                    target.rotation_mode = 'QUATERNION'
                    target.matrix_basis = source.matrix_basis.copy()
                    for channel in ('location', 'rotation_quaternion', 'scale'):
                        target.keyframe_insert(channel, frame=frame, group=target.name)
        for index, info in enumerate(infos):
            world_poses = samples['world_' + str(index)][:, None] @ samples['pose_' + str(index)]
            changes = np.max(np.abs(np.diff(world_poses, axis=0)), axis=(2, 3)) > 1e-5
            info['bone_motion_end'] = {name: int(np.flatnonzero(changes[:, n])[-1]+1) if changes[:, n].any() else 0
                                       for n, name in enumerate(info['bones'])}
        np.savez_compressed(staging / 'source.npz', **samples)
        window.scene = scratch
        for obj in scratch.objects:
            obj.select_set(True)
        context.view_layer.objects.active = copies[0][1]
        _export(staging / 'animation.fbx', True)
        for _, clone, _ in copies:
            clone.data.pose_position = 'REST'
        scratch.frame_set(scene.frame_start)
        for _, clone in cameras:
            clone.select_set(False)
        _export(staging / 'rest.fbx', False)
        camera_infos = []
        for obj in scratch.objects:
            obj.select_set(False)
        for camera, clone in cameras:
            clone.select_set(True)
            path = staging / (clone.name + '.fbx')
            _export(path, True)
            clone.select_set(False)
            camera_infos.append({'name': camera.name, 'export_name': clone.name,
                                 'model_file': str(path), 'active': camera == scene.camera,
                                 **camera_layouts[camera.name]})
        return {'scene_name': scene.name, 'folder': str(folder), 'working_file': str(working),
                'transfer': str(staging), 'characters': infos, 'cameras': camera_infos,
                'frame_start': scene.frame_start, 'frame_end': scene.frame_end,
                'fps': scene.render.fps / scene.render.fps_base,
                'source_blend': bpy.data.filepath, 'pending': False}
    finally:
        window.scene = scene
        scene.frame_set(old_frame, subframe=old_subframe)
        window.scene = old_scene
        if scratch:
            bpy.data.scenes.remove(scratch)
        for key in ('objects', 'meshes', 'armatures', 'cameras', 'actions'):
            collection = getattr(bpy.data, key)
            for item in set(collection) - before[key]:
                collection.remove(item, do_unlink=True)
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in old_selection:
            obj.select_set(True)
        context.view_layer.objects.active = old_active
        if old_active and old_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=old_mode)
