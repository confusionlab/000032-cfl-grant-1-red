"""Native Blender comparison frames only. Never save the artist's blend file."""
from pathlib import Path
import argparse,sys,time,json,hashlib
import bpy
p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--root',required=True);p.add_argument('--limit',type=int,default=0)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);root=Path(a.root).resolve();root.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),load_ui=False,use_scripts=False)
repo=Path(__file__).resolve().parents[2]
for image in bpy.data.images:
    if 'anniversary_lounge' in image.name:
        image.filepath=str(repo/'public/animation/original/anniversary_lounge_2k.hdr');image.reload()
# Match the already exported source cache's documented membership tolerance.
# Private node copies in this background process only; no blend save is called.
for scene_name,suffix in [('dance',''),('hug','.003')]:
    for prefix in ['Layer','Main']:
        obj=bpy.data.objects[prefix+'_PAINTFILTER_LAYER'+suffix]
        mod=next(m for m in obj.modifiers if m.type=='NODES');group=mod.node_group.copy();mod.node_group=group
        for name in ['Compare.013','Compare.015','Compare.016','Compare.017']:
            group.nodes[name].inputs['B'].default_value=.0001
records=[];count=0;start=time.monotonic()
for scene_name,first,last in [('dance',1,80),('hug',46,137)]:
    scene=bpy.data.scenes[scene_name];bpy.context.window.scene=scene
    if scene_name=='hug':scene.objects['Sphere'].hide_render=False
    scene.render.resolution_percentage=100;scene.render.use_border=False;scene.render.use_crop_to_border=False
    scene.eevee.taa_render_samples=16  # Match the actual Three.js movie capture.
    scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA'
    dest=root/'blender-comparison-frames'/scene_name;dest.mkdir(parents=True,exist_ok=True)
    for frame in range(first,last+1):
        image=dest/f'{frame:04d}.png';scene.frame_set(frame);scene.render.filepath=str(image)
        t=time.monotonic()
        if not image.exists():bpy.ops.render.render(write_still=True)
        records.append({'scene':scene_name,'frame':frame,'path':str(image),'seconds':time.monotonic()-t,'samples':scene.eevee.taa_render_samples,'sha256':hashlib.sha256(image.read_bytes()).hexdigest()})
        (root/'native-render-manifest.json').write_text(json.dumps({'status':'rendering','comparisonOnly':True,'sourceSaved':False,'sourceMembershipTolerance':.0001,'blenderVersion':bpy.app.version_string,'frames':records},indent=2))
        count+=1;print('MATCHED_NATIVE_FRAME',scene_name,frame,'seconds',round(records[-1]['seconds'],2),'elapsed',round(time.monotonic()-start,2),flush=True)
        if a.limit and count>=a.limit:break
    if a.limit and count>=a.limit:break
status='complete' if len(records)==172 else 'partial'
(root/'native-render-manifest.json').write_text(json.dumps({'status':status,'comparisonOnly':True,'sourceSaved':False,'sourceMembershipTolerance':.0001,'blenderVersion':bpy.app.version_string,'frames':records},indent=2))
print('MATCHED_NATIVE_DONE',status,count,flush=True)
