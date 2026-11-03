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
    evaluated_body = body.evaluated_get(depsgraph)
    extent = max((evaluated_body.matrix_world @ Vector(corner) - center).length for corner in evaluated_body.bound_box)
    feather = max(.04, extent * .12)
    return {'schema':'custom-paint-hand-bleed/1', 'sourceFrame':source_frame,
            'center':list(center), 'maxRadius':extent + feather * 2, 'feather':feather,
            'start':685, 'peak':797, 'end':826}
