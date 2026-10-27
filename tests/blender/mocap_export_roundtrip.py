"""Verify exact preview/reference transport and report native rig adjustments."""
import bpy
import json
from pathlib import Path
import sys
import math

root=Path(sys.argv[sys.argv.index('--')+1]).resolve()
meta=json.loads((root/'selection.json').read_text(encoding='utf-8'))
assert meta['schema']=='dance-library-selection-1'


def samples(file):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.fps=meta['fps']
    if file.suffix=='.glb':
        bpy.ops.import_scene.gltf(filepath=str(file))
    else:
        bpy.ops.import_scene.fbx(filepath=str(file),use_anim=True,anim_offset=0,automatic_bone_orientation=False)
    rig=next(o for o in scene.objects if o.type=='ARMATURE')
    first,last=rig.animation_data.action.frame_range
    assert int(round(last-first))+1==meta['frames'],(file.name,first,last)
    data=[]
    for i in range(meta['frames']):
        scene.frame_set(int(round(first))+i)
        bpy.context.view_layer.update()
        data.append({b.name:rig.matrix_world@b.matrix for b in rig.pose.bones})
    return data


source=samples(root/'selection.glb')
report={'frames':meta['frames'],'fps':meta['fps'],'joints':len(source[0]),'files':{}}
for name in ['selection.fbx','native-reference.fbx','native-verification.fbx']:
    if not (root/name).is_file():continue
    target=samples(root/name)
    positions=max((a[k].translation-b[k].translation).length for a,b in zip(source,target) for k in a)
    angles=[a[k].to_quaternion().rotation_difference(b[k].to_quaternion()).angle for a,b in zip(source,target) for k in a]
    rotations=max(min(angle,2*math.pi-angle) for angle in angles)
    report['files'][name]={'maxPositionErrorMeters':positions,'maxRotationErrorRadians':rotations}
    report['files'][name]['worstBones']=sorted([(k,max((a[k].translation-b[k].translation).length for a,b in zip(source,target))) for k in source[0]],key=lambda item:-item[1])[:12]
    indices=[0,(meta['frames']-1)//2,meta['frames']-1]
    report['files'][name]['rootSamples']={'source':[list(source[i]['mixamorig:Hips'].translation) for i in indices],'target':[list(target[i]['mixamorig:Hips'].translation) for i in indices]}
(root/'roundtrip-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
assert report['files']['selection.fbx']['maxPositionErrorMeters']<.001,report
if 'native-reference.fbx' in report['files']:
    assert report['files']['native-reference.fbx']['maxPositionErrorMeters']<.001,report
print('MOCAP_TRANSPORT_VERIFIED',json.dumps(report),flush=True)
