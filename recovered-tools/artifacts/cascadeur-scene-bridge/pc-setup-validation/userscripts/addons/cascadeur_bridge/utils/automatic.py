"""Prepare a single Blender-owned character for an automatic Cascadeur round trip."""
import hashlib
import os
import uuid

import bpy


def selected_character(context):
    rigs = set()
    for obj in context.selected_objects:
        if obj.type == 'ARMATURE':
            rigs.add(obj)
        elif obj.type == 'MESH' and obj.find_armature():
            rigs.add(obj.find_armature())
    if len(rigs) != 1:
        raise ValueError('Select one character mesh or armature. Send each character separately.')
    rig = rigs.pop()
    if any(p.constraints for p in rig.pose.bones):
        raise ValueError('Automatic mode expects a Mixamo deform skeleton without control-rig constraints. Use a manual mode for a control rig.')
    meshes = [o for o in context.scene.objects
              if o.type == 'MESH' and o.find_armature() == rig and o.visible_get()]
    if not meshes:
        raise ValueError('The selected armature has no visible skinned mesh in this scene.')
    return rig, meshes


def prepare(context, file_path, export_fbx):
    rig, meshes = selected_character(context)
    original_selection = list(context.selected_objects)
    original_active = context.view_layer.objects.active
    original_mode = original_active.mode if original_active else 'OBJECT'
    original_pose = rig.data.pose_position
    rest_path = os.path.splitext(file_path)[0] + '-rest.fbx'
    try:
        if original_active and original_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in [rig] + meshes:
            obj.select_set(True)
        context.view_layer.objects.active = rig
        export_fbx(file_path, automatic=True)
        rig.data.pose_position = 'REST'
        export_fbx(rest_path, automatic=True, bake_animation=False)
    finally:
        rig.data.pose_position = original_pose
        for obj in context.selected_objects:
            obj.select_set(False)
        for obj in original_selection:
            obj.select_set(True)
        context.view_layer.objects.active = original_active
        if original_active and original_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=original_mode)
    identity = character_key(rig)
    return {
        'import_method': 'bridge_auto',
        'file_path': file_path,
        'rest_path': rest_path,
        'source_key': identity,
        'character_name': rig.name,
        'bone_names': [b.name for b in rig.data.bones if b.use_deform],
        'fps': context.scene.render.fps / context.scene.render.fps_base,
        'frame_start': context.scene.frame_start,
        'frame_end': context.scene.frame_end,
    }


def character_key(rig):
    source = bpy.data.filepath
    if not source:
        source = bpy.app.driver_namespace.setdefault('cbb_unsaved_source', uuid.uuid4().hex)
    return hashlib.sha256((os.path.realpath(source) + '\0' + rig.name).encode()).hexdigest()[:24]
