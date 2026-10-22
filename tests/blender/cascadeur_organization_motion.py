"""Compare every joint/camera sample of the preserved artist scene and repair."""
import bpy
import json
from pathlib import Path
import re

OUT = Path(__file__).resolve().parents[2] / 'artifacts/cascadeur-scene-bridge/organization-repair'

def imported(path):
    previous = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path), use_anim=True, anim_offset=0)
    return list(set(bpy.data.objects)-previous)

left, right = imported(OUT/'before.fbx'), imported(OUT/'after.fbx')

def samples(objects):
    result = {}
    for obj in objects:
        if obj.type == 'ARMATURE':
            for bone in obj.pose.bones:
                result[bone.name] = obj.matrix_world @ bone.matrix
        elif obj.type == 'CAMERA':
            name = re.sub(r'\.\d{3}$', '', obj.name)
            result[name] = obj.matrix_world.copy()
            result[name+'/lens'] = obj.data.lens
    return result

maximum = 0
worst = None
frames = 2180
for frame in range(frames+1):
    bpy.context.scene.frame_set(frame)
    a, b = samples(left), samples(right)
    assert a.keys() == b.keys()
    for name in a:
        error = abs(a[name]-b[name]) if name.endswith('/lens') else max(
            abs(a[name][i][j]-b[name][i][j]) for i in range(4) for j in range(4))
        if error > maximum:
            maximum, worst = error, [frame, name]
report = {'frames_checked': frames+1, 'channels': len(a), 'max_error': maximum, 'worst': worst}
(OUT/'motion-verification.json').write_text(json.dumps(report, indent=2))
print('ORGANIZATION_MOTION_COMPARISON', report)
assert maximum < 1e-4, report
print('ARTIST_ANIMATION_PRESERVED_OK')
