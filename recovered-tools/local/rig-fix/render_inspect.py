import bpy, math, json
from pathlib import Path
from mathutils import Vector, Matrix
bpy.ops.wm.open_mainfile(filepath=str(Path('local/rig-fix/live-before.blend').resolve()),use_scripts=False)
body=bpy.data.objects['Human.Body']; rig=bpy.data.objects['Human.Rig']
vs=body.data.vertices
for z in [.05,.08,.1,.15,.25,.35,.45,.55,.65,.75,.8,.85,.9]:
    points=[v.co for v in vs if abs(v.co.z-z)<.012 and v.co.x>0]
    if points: print('SECTION',z, len(points), [[round(min(v[i] for v in points),4),round(max(v[i] for v in points),4)] for i in range(3)])
adj=[[] for _ in vs]
for e in body.data.edges:
    a,b=e.vertices;adj[a].append(b);adj[b].append(a)
seen=set(); comps=[]
for i in range(len(vs)):
    if i in seen:continue
    stack=[i];seen.add(i); component=[]
    while stack:
        v=stack.pop();component.append(v)
        for w in adj[v]:
            if w not in seen:seen.add(w);stack.append(w)
    comps.append(component)
print('COMPONENTS',[(len(c),[[round(min(vs[v].co[i] for v in c),3),round(max(vs[v].co[i] for v in c),3)] for i in range(3)]) for c in comps if len(c)>10])
scene=bpy.data.scenes.new('Rig Inspection');bpy.context.window.scene=scene
scene.render.engine='BLENDER_EEVEE';scene.render.resolution_x=1200;scene.render.resolution_y=900;scene.render.resolution_percentage=100
scene.world=bpy.data.worlds.new('Rig Review World');scene.world.color=(.25,.25,.25)
gray=bpy.data.materials.new('Review clay');gray.diffuse_color=(.32,.38,.44,1)
orange=bpy.data.materials.new('Review bones');orange.diffuse_color=(1,.28,.04,1)
for offset,angle in [(-.65,0),(.65,math.pi/2)]:
    mat=Matrix.Translation((offset,0,0)) @ Matrix.Rotation(angle,4,'Z')
    o=bpy.data.objects.new('Base rest mesh',body.data);scene.collection.objects.link(o);o.matrix_world=mat
    for slot in o.material_slots:slot.link='OBJECT';slot.material=gray
    for b in rig.data.bones:
        if not any(k in b.name for k in ['Leg','Foot','Toe','Hips']):continue
        # Overlay the anatomical chain just in front of the silhouette.
        a=mat @ b.head_local;z=mat @ b.tail_local;a.y=-.24;z.y=-.24
        bpy.ops.mesh.primitive_cylinder_add(vertices=8,radius=.005,depth=(z-a).length,location=(a+z)/2)
        bone=bpy.context.object;bone.rotation_euler=(z-a).to_track_quat('Z','Y').to_euler();bone.data.materials.append(orange)
cam=bpy.data.objects.new('Review Camera',bpy.data.cameras.new('Review Camera'));scene.collection.objects.link(cam)
cam.location=(0,-4,.9);cam.rotation_euler=(Vector((0,0,.9))-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.type='ORTHO';cam.data.ortho_scale=2.7;scene.camera=cam
light=bpy.data.objects.new('Review Key',bpy.data.lights.new('Review Key','AREA'));scene.collection.objects.link(light);light.location=(0,-3,4);light.rotation_euler=(Vector((0,0,1))-light.location).to_track_quat('-Z','Y').to_euler();light.data.energy=500;light.data.shape='DISK';light.data.size=4
scene.render.filepath=str(Path('local/rig-fix/before-rest.png').resolve());bpy.ops.render.render(write_still=True)
