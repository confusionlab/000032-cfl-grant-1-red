"""Read hand attachment in an isolated source export; never edits scene data."""
from mathutils import Vector


def hand_bleed_metadata(scene, camera, source_frame, depsgraph):
    if scene.name not in ('SH030_Exit', 'SH030_Ending') or not camera.name.endswith('.Together'):
        return None
    rig = next((o for o in scene.objects if o.type == 'ARMATURE' and '.Red.Control.Red.' in o.name), None)
    body = next((o for o in scene.objects if o.type == 'MESH' and '.Red.Control.Red.Body' in o.name), None)
    if not rig or not body:
        raise ValueError('Ending hand bleed requires the original Red rig and body.')
    evaluated_rig = rig.evaluated_get(depsgraph)
    hand = evaluated_rig.pose.bones.get('mixamorig:RightHand')
    if not hand:
        raise ValueError('Ending hand bleed requires the original Red right-hand bone.')
    center = evaluated_rig.matrix_world @ hand.tail
    # Bound pigment to the posed right arm, never the torso/head/other limbs.
    # These capsules are metadata only; no source geometry or stroke path changes.
    arm = []
    for name, width in [('RightHand', .65), ('RightForeArm', .22), ('RightArm', .24)]:
        bone = evaluated_rig.pose.bones.get('mixamorig:' + name)
        if not bone:
            raise ValueError('Ending hand bleed requires the original Red right-arm bones.')
        start, end = evaluated_rig.matrix_world @ bone.head, evaluated_rig.matrix_world @ bone.tail
        length = (end - start).length
        if name == 'RightArm':
            start = start.lerp(end, .15)  # Finish on the arm side of the shoulder.
        if name == 'RightHand':
            end += (end - start) * .35  # Include the fingertips.
        arm.append({'start':list(start), 'end':list(end), 'radius':max(.025, length * width)})
    feather = min(c['radius'] for c in arm) * .3
    extent = max((Vector(point) - center).length + c['radius'] for c in arm for point in (c['start'], c['end']))
    return {'schema':'custom-paint-hand-bleed/1', 'sourceFrame':source_frame,
            'center':list(center), 'maxRadius':extent + feather * 2, 'feather':feather,
            'start':685, 'peak':797, 'end':826, 'arm':arm, 'armFeather':feather}
