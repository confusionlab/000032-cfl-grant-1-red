"""Create a timing-preserving BVH derivative in an empty background Blender scene."""
import bpy
import json
import math
from pathlib import Path
import sys
import uuid
from mathutils import Matrix

request = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text(encoding='utf-8'))
source, output = Path(request['source']).resolve(), Path(request['output']).resolve()
if source == output or source.suffix.lower() != '.fbx' or output.exists():
    raise ValueError('Use a new BVH output beside a preserved original FBX')
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
scene.render.fps_base = 1
bpy.ops.import_scene.fbx(filepath=str(source), use_anim=True, anim_offset=0,
                         automatic_bone_orientation=False)
if abs(scene.render.fps / scene.render.fps_base - 30) > .001:
    raise ValueError('The FBX is not 30 fps; download with the documented sampling settings')
rigs = [obj for obj in scene.objects if obj.type == 'ARMATURE']
if len(rigs) != 1:
    raise ValueError('Expected one Mixamo armature')
rig = rigs[0]
if not rig.animation_data or not rig.animation_data.action:
    raise ValueError('The FBX has no animated skeleton')
first, last = rig.animation_data.action.frame_range
first, last = round(first), round(last)
if last <= first:
    raise ValueError('Static poses are not dance captures')
scene.frame_start, scene.frame_end = first, last
# The browser reads Y-up BVH. Sample original world motion and rest axes,
# including the FBX object's scale/rotation, without changing the source rig.
axis = Matrix.Rotation(-math.pi / 2, 4, 'X')
rest = {bone.name: axis @ rig.matrix_world @ bone.matrix_local for bone in rig.data.bones}
names = {name: name.replace(':', '_').replace(' ', '_') for name in rest}
original_name = {value: key for key, value in names.items()}
if len(original_name) != len(names):
    raise ValueError('Bone names collide after normalization')
poses = []
for frame in range(first, last + 1):
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    poses.append({bone.name: axis @ rig.matrix_world @ bone.matrix for bone in rig.pose.bones})
roots = [bone for bone in rig.data.bones if not bone.parent]
if len(roots) != 1:
    raise ValueError('Expected one connected character skeleton')
lines, ordered = ['HIERARCHY'], []


def vector(value):
    return ' '.join(f'{component:.9f}' for component in value)


def node(bone, level=0):
    ordered.append(bone)
    indent = '\t' * level
    offset = rest[bone.name].translation.copy()
    if bone.parent:
        offset -= rest[bone.parent.name].translation
    lines.extend([f'{indent}{"JOINT" if bone.parent else "ROOT"} {names[bone.name]}',
                  indent + '{', indent + '\tOFFSET ' + vector(offset),
                  indent + '\tCHANNELS 6 Xposition Yposition Zposition Zrotation Yrotation Xrotation'])
    for child in bone.children:
        node(child, level + 1)
    if not bone.children:
        tail = axis @ rig.matrix_world @ bone.tail_local
        lines.extend([indent + '\tEnd Site', indent + '\t{',
                      indent + '\t\tOFFSET ' + vector(tail-rest[bone.name].translation), indent + '\t}'])
    lines.append(indent + '}')


node(roots[0])
lines.extend(['MOTION', f'Frames: {len(poses)}', 'Frame Time: 0.0333333333333333'])
previous = {}
for desired in poses:
    # BVH has identity rest rotations. Global rotations are measured deltas
    # from rest; local channels are relative to the parent's delta. Position
    # channels preserve non-root translations too. The original is untouched.
    rotations = {name: matrix.to_quaternion() @ rest[name].to_quaternion().inverted()
                 for name, matrix in desired.items()}
    values = []
    for bone in ordered:
        rotation = rotations[bone.name]
        location = desired[bone.name].translation.copy()
        offset = rest[bone.name].translation.copy()
        if bone.parent:
            parent = bone.parent.name
            inverse = rotations[parent].inverted()
            rotation = inverse @ rotation
            location = inverse @ (location-desired[parent].translation)
            offset -= rest[parent].translation
        location -= offset
        # Z-Y-X channels correspond to Blender's XYZ Euler composition.
        euler = rotation.to_euler('XYZ', previous[bone.name]) if bone.name in previous else rotation.to_euler('XYZ')
        previous[bone.name] = euler.copy()
        values.extend(location)
        values.extend(math.degrees(euler[index]) for index in (2, 1, 0))
    lines.append(vector(values))
temporary = output.with_name(output.stem + '-' + uuid.uuid4().hex + '.tmp.bvh')
temporary.write_text('\n'.join(lines) + '\n', encoding='utf-8')
temporary.rename(output)
# The Node importer compares these independent Blender samples with the exact
# Three.js BVH reader used by the viewer before adding a catalog entry.
output.with_suffix('.samples.json').write_text(json.dumps([
    {names[name]: list(matrix.translation) for name, matrix in desired.items()} for desired in poses
]), encoding='utf-8')
result = {'sourceFps': 30, 'sourceFrames': last-first+1,
          'firstFrame': first, 'lastFrame': last, 'bones': len(rig.data.bones),
          'upAxis': 'Y'}
output.with_suffix('.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print('MIXAMO_BVH_READY', json.dumps(result), flush=True)
