# SPDX-License-Identifier: GPL-3.0-or-later
"""Identity and change detection shared by the UI and isolated worker."""
import hashlib
import json
from pathlib import Path


def curves(rig):
    anim = rig.animation_data
    if not anim or not anim.action:
        return []
    return [c for layer in anim.action.layers for strip in layer.strips
            if strip.type == 'KEYFRAME' for bag in strip.channelbags
            if anim.action_slot and bag.slot_handle == anim.action_slot.handle for c in bag.fcurves]


def fingerprint(scene, rig):
    """Include the entire action and parent chain; cursor/selection are irrelevant."""
    import array
    digest = hashlib.sha256()
    def add(value):
        digest.update(json.dumps(value, sort_keys=True).encode())
    add([scene.name, scene.render.fps, scene.render.fps_base,
         scene.frame_start, scene.frame_end])
    add([(b.name, b.parent.name if b.parent else None, list(map(list, b.matrix_local)))
         for b in rig.data.bones])
    animated_bones = {c.data_path for c in curves(rig)}
    add([(b.name, b.rotation_mode, {
        p: list(getattr(b, p)) for p in ('location', 'rotation_euler', 'rotation_quaternion', 'scale')
        if b.path_from_id(p) not in animated_bones}) for b in rig.pose.bones])
    obj = rig
    while obj:
        # matrix_basis is evaluated at the cursor; use underlying channels only
        # for nonanimated objects, and curves for animated channels.
        cs = curves(obj)
        animated = {c.data_path for c in cs}
        add([obj.name, list(map(list, obj.matrix_parent_inverse)), obj.rotation_mode,
             {p: list(getattr(obj, p)) for p in
              ('location', 'rotation_euler', 'rotation_quaternion', 'scale') if p not in animated}])
        for c in sorted(cs, key=lambda c: (c.data_path, c.array_index)):
            add([c.data_path, c.array_index, c.extrapolation,
                 [(p.interpolation, p.handle_left_type, p.handle_right_type) for p in c.keyframe_points]])
            for prop in ('co', 'handle_left', 'handle_right'):
                values = array.array('f', [0]) * (len(c.keyframe_points) * 2)
                c.keyframe_points.foreach_get(prop, values)
                digest.update(values.tobytes())
        obj = obj.parent
    return digest.hexdigest()


def validate(rig):
    if rig.library or rig.data.library or rig.constraints or any(b.constraints for b in rig.pose.bones):
        raise ValueError('Use a local FK character without constraints for this workflow.')
    obj = rig
    while obj:
        anim = obj.animation_data
        if obj.constraints or (anim and (anim.drivers or any(not t.mute for t in anim.nla_tracks))):
            raise ValueError('Mute NLA and remove constraints/drivers from the character hierarchy first.')
        if any(c.modifiers for c in curves(obj)):
            raise ValueError('Bake animation curve modifiers before sending.')
        obj = obj.parent
    if not {'mixamorig:Hips', 'mixamorig:Head', 'mixamorig:LeftHand', 'mixamorig:RightFoot'}.issubset(rig.data.bones.keys()):
        raise ValueError('Automatic setup currently supports the project Mixamo characters.')


def folder(source, scene, rig):
    key = hashlib.sha256(json.dumps([str(Path(source).resolve()), scene.name, rig.name]).encode()).hexdigest()[:16]
    return Path(source).parent / 'Animation Transfers' / key


def group_fingerprint(scene, rigs):
    rigs = sorted(rigs, key=lambda rig: rig.name)
    if len(rigs) == 1:
        return fingerprint(scene, rigs[0])
    return hashlib.sha256(json.dumps([(rig.name, fingerprint(scene, rig)) for rig in rigs]).encode()).hexdigest()


def group_folder(source, scene, rigs):
    rigs = sorted(rigs, key=lambda rig: rig.name)
    if len(rigs) == 1:
        return folder(source, scene, rigs[0])
    key = hashlib.sha256(json.dumps([str(Path(source).resolve()), scene.name,
                                    [rig.name for rig in rigs]]).encode()).hexdigest()[:16]
    return Path(source).parent / 'Animation Transfers' / key


def character_info(rig):
    prefix = 'ART_' + hashlib.sha256(rig.name.encode()).hexdigest()[:8] + '__'
    names = {bone.name: prefix + bone.name.replace(':', '_') for bone in rig.data.bones}
    if len(set(names.values())) != len(names) or any(len(name) > 63 for name in names.values()):
        raise ValueError('Character bone names cannot be uniquely represented in FBX.')
    return {'name': rig.name, 'prefix': prefix, 'bones': names}


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temporary.replace(path)
