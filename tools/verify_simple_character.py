"""Validate the corrected character in isolation; never save the input blends."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0,str(Path(__file__).resolve().parent))
import simple_blender_tools as helpers


def matrix(m):
    return [round(float(v),5) for row in m for v in row]


def state():
    actions = {a.name:[(f.data_path,f.array_index,[(list(k.co),k.interpolation) for k in f.keyframe_points])
                        for l in a.layers for s in l.strips for bag in s.channelbags for f in bag.fcurves]
               for a in bpy.data.actions}
    objects = {o.name:{'matrix':matrix(o.matrix_basis),'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None,
                       'pose':[(b.name,matrix(b.matrix_basis)) for b in o.pose.bones] if o.type=='ARMATURE' else None,
                       'materials':[s.material.name if s.material else None for s in o.material_slots] if o.type=='MESH' else None}
               for o in bpy.data.objects}
    return {'actions':actions,'objects':objects}


def posed_mesh(body,rig,side=None):
    rig.animation_data_clear()
    for b in rig.pose.bones:
        b.matrix_basis.identity()
    if side:
        for suffix,degrees in [('UpLeg',-25),('Leg',70),('Foot',-15)]:
            bone=rig.pose.bones['mixamorig:'+side+suffix]
            bone.rotation_mode='XYZ';bone.rotation_euler.x=math.radians(degrees)
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    evaluated=body.evaluated_get(dg)
    mesh=bpy.data.meshes.new_from_object(evaluated,depsgraph=dg)
    return mesh


def render_review(body,rig,out,label):
    source_scene=bpy.context.window.scene
    frozen=[]
    for side in [None,'Left','Right']:
        frozen.append(posed_mesh(body,rig,side))
    scene=bpy.data.scenes.new('QA.Rig '+label);bpy.context.window.scene=scene
    scene.render.engine='BLENDER_EEVEE'
    scene.render.resolution_x=1500;scene.render.resolution_y=850;scene.render.resolution_percentage=100
    scene.world=bpy.data.worlds.new('QA.World');scene.world.color=(.15,.15,.15)
    material=bpy.data.materials.new('QA.Clay');material.use_nodes=True
    material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.42,.48,.56,1)
    material.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.6
    for i,mesh in enumerate(frozen):
        obj=bpy.data.objects.new('QA.'+str(i),mesh);scene.collection.objects.link(obj)
        obj.location=((i-1)*1.35,0,0)
        obj.rotation_euler.z=.35
        for slot in obj.material_slots:slot.link='OBJECT';slot.material=material
    cam=bpy.data.objects.new('QA.Camera',bpy.data.cameras.new('QA.Camera'));scene.collection.objects.link(cam)
    cam.location=(0,-5,1);cam.rotation_euler=(Vector((0,0,.9))-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.type='ORTHO';cam.data.ortho_scale=4.8;scene.camera=cam
    light=bpy.data.objects.new('QA.Light',bpy.data.lights.new('QA.Light','AREA'));scene.collection.objects.link(light)
    light.location=(-1,-3,4);light.rotation_euler=(Vector((0,0,1))-light.location).to_track_quat('-Z','Y').to_euler();light.data.energy=700;light.data.size=5
    scene.render.filepath=str(out/(label+'-leg-poses.png'));bpy.ops.render.render(write_still=True)
    bpy.context.window.scene=source_scene


def main():
    p=argparse.ArgumentParser();p.add_argument('--before',required=True);p.add_argument('--after',required=True);p.add_argument('--output',required=True)
    args=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    hashes={path:hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in [args.before,args.after]}
    bpy.ops.wm.open_mainfile(filepath=args.before,use_scripts=False)
    before=state()
    geometry=[tuple(v.co) for v in bpy.data.objects['Human.Body'].data.vertices]
    bpy.context.window.scene=bpy.data.scenes['01_ASSETS']
    render_review(bpy.data.objects['Human.Body'],bpy.data.objects['Human.Rig'],out,'before')
    bpy.ops.wm.open_mainfile(filepath=args.after,use_scripts=False)
    after=state()
    if before!=after:
        delta={'actionsChanged':before['actions']!=after['actions'], 'objects':{
            name:{key:{'before':value,'after':after['objects'].get(name,{}).get(key)} for key,value in old.items() if after['objects'].get(name,{}).get(key)!=value}
            for name,old in before['objects'].items() if after['objects'].get(name)!=old}}
        (out/'state-delta.json').write_text(json.dumps(delta,indent=2))
    assert before==after,'Existing transforms, poses, actions or colors changed'
    assert geometry==[tuple(v.co) for v in bpy.data.objects['Human.Body'].data.vertices],'Source shape changed'
    helpers.sync_instances()
    assert state()==after,'Refresh changed artist transforms/poses/actions/colors'
    bpy.context.window.scene=bpy.data.scenes['01_ASSETS']
    body,rig=bpy.data.objects['Human.Body'],bpy.data.objects['Human.Rig']
    expected={'Hips':None,'Spine':'Hips','Spine1':'Spine','Spine2':'Spine1','Neck':'Spine2','Head':'Neck','HeadTop_End':'Head'}
    for side in ['Left','Right']:
        for name,parent in [('Shoulder','Spine2'),('Arm',side+'Shoulder'),('ForeArm',side+'Arm'),('Hand',side+'ForeArm'),('UpLeg','Hips'),('Leg',side+'UpLeg'),('Foot',side+'Leg'),('ToeBase',side+'Foot'),('Toe_End',side+'ToeBase')]:
            expected[side+name]=parent
        for finger in ['Thumb','Index','Middle','Ring','Pinky']:
            for index in range(1,5):
                expected[side+'Hand'+finger+str(index)]=side+'Hand'+(finger+str(index-1) if index>1 else '')
    assert len(rig.data.bones)==65 and len(expected)==65
    for name,parent in expected.items():
        bone=rig.data.bones['mixamorig:'+name]
        assert (bone.parent.name if bone.parent else None)==('mixamorig:'+parent if parent else None),'Non-standard Mixamo hierarchy'
        assert bone.length>1e-5
    assert all(not b.constraints for b in rig.pose.bones),'Unexpected custom constraint/control layer'
    assert all(abs(s-1)<1e-6 for s in rig.scale),'Armature has unapplied scale'
    animatica={'marionetteRuntimeTested':False,'mixamo65BoneHierarchy':True}
    addons=Path(bpy.utils.user_resource('SCRIPTS'))/'addons'
    if (addons/'animatica_blender').is_dir():
        sys.path.insert(0,str(addons))
        from animatica_blender import request_builder
        for label in ['Human','Red','Black']:
            skeleton=request_builder.armature_to_skeleton(bpy.data.objects[label+'.Rig'])
            joints=skeleton['joints']
            assert sum(j['parent'] is None for j in joints)==1
            assert {j['name'] for j in joints}=={'mixamorig:'+name for name in expected}
            seen=set()
            for joint in joints:
                assert joint['parent'] is None or joint['parent'] in seen
                seen.add(joint['name'])
        animatica['installedChoreographerSkeletonReader']='passed for Human, Red and Black'
    users=[o for o in bpy.data.objects if o.type=='MESH' and o.data==body.data]
    assert len(users)==10
    assert all([g.name for g in o.vertex_groups]==[g.name for g in body.vertex_groups] for o in users)
    assert all(next(m for m in o.modifiers if m.type=='ARMATURE').object.data==rig.data for o in users)
    for side,sign in [('Left',1),('Right',-1)]:
        ankle=rig.data.bones['mixamorig:'+side+'Foot'].head_local
        assert abs(ankle.z-.085)<1e-6 and abs(ankle.x-sign*.105)<1e-6
    for v in body.data.vertices:
        if v.co.z<.95:
            assert abs(sum(g.weight for g in v.groups)-1)<1e-5
        if v.co.z<.395:
            expected='Left' if v.co.x>0 else 'Right'
            assert all(('mixamorig:'+expected) in body.vertex_groups[g.group].name for g in v.groups if g.weight>1e-6),'Opposite-side lower-leg influence'
    # A one-sided knee/hip pose must move its own boot and leave the other boot
    # unchanged. Tests both sides against the actual evaluated Blender mesh.
    rest=posed_mesh(body,rig)
    rest_positions=[v.co.copy() for v in rest.vertices]
    movements={}
    for side,sign in [('Left',1),('Right',-1)]:
        posed=posed_mesh(body,rig,side)
        own=[(v.co-rest_positions[v.index]).length for v in posed.vertices if geometry[v.index][2]<.12 and geometry[v.index][0]*sign>0]
        other=[(v.co-rest_positions[v.index]).length for v in posed.vertices if geometry[v.index][2]<.12 and geometry[v.index][0]*sign<0]
        assert max(other)<1e-5 and max(own)>.15,'Independent leg deformation failed'
        assert all(math.isfinite(c) for v in posed.vertices for c in v.co)
        movements[side]={'ownBootMaxMovement':max(own),'otherBootMaxMovement':max(other)}
    render_review(body,rig,out,'after')
    # Test inheritance with a new base modifier, group, and attached mesh part.
    modifier=body.modifiers.new('QA.Base Modifier','TRIANGULATE')
    body.vertex_groups.new(name='QA.Base Group')
    accessory=bpy.data.objects.new('QA.Base Accessory',bpy.data.meshes.new('QA.Base Accessory'))
    accessory.data.from_pydata([(0,0,1),(0,.02,1),(.02,0,1)],[],[(0,1,2)])
    accessory.data.materials.append(body.material_slots[0].material)
    accessory.parent=rig
    bpy.data.collections['Asset.Human'].objects.link(accessory)
    helpers.sync_instances()
    for label in ['Red','Black']:
        variant=bpy.data.collections['Asset.'+label]
        assert variant['sb_base_asset']==bpy.data.collections['Asset.Human']
        parts=[o for o in variant.objects if o.get('sb_base_object')==accessory]
        assert len(parts)==1 and parts[0].data==accessory.data
        assert parts[0].parent==bpy.data.objects[label+'.Rig']
        assert all(s.material==variant['sb_variant_material'] for s in parts[0].material_slots)
    assert all(o.modifiers.get('QA.Base Modifier') and o.vertex_groups.get('QA.Base Group') for o in users)
    for path,checksum in hashes.items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==checksum
    report={'artistEditsPreserved':True,'meshShapePreserved':True,'sharedMeshUsers':len(users),'sharedSkeleton':True,'baseModifierGroupAccessoryInheritance':True,'normalizedLegWeights':True,'legMovement':movements,'animatica':animatica}
    (out/'verification.json').write_text(json.dumps(report,indent=2));print('RIG_VERIFIED',json.dumps(report),flush=True)


if __name__=='__main__':main()
