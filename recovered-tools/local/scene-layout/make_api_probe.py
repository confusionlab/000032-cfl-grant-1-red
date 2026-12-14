from pathlib import Path
import json
p=Path(__file__).resolve().parent;b=json.loads((p/'backup.json').read_text())['structuredContent']['result']
code='''import bpy
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
samples=[]
for f in [1,100,250,500,750,1000]:
 s.frame_set(f);samples.append({'frame':f,'camera':list(s.camera.matrix_world.translation),'cameraQuaternion':list(s.camera.matrix_world.to_quaternion())})
g=bpy.data.node_groups.new('_APIProbe','GeometryNodeTree');types={}
for t in ['GeometryNodeMeshToPoints','GeometryNodeSetID','GeometryNodeInputID','ShaderNodeTexWhiteNoise','FunctionNodeRotateVector','FunctionNodeInvertRotation','GeometryNodeDeleteGeometry','GeometryNodeInputSceneTime','GeometryNodeObjectInfo','GeometryNodeInputActiveCamera']:
 try:
  n=g.nodes.new(t);types[t]={'inputs':[(x.name,x.type) for x in n.inputs],'outputs':[(x.name,x.type) for x in n.outputs]}
 except Exception as e:types[t]=str(e)
result={'samples':samples,'nodeTypes':types,'camera':{'sensorFit':s.camera.data.sensor_fit,'lens':s.camera.data.lens,'angleX':s.camera.data.angle_x,'angleY':s.camera.data.angle_y,'clipEnd':s.camera.data.clip_end,'frame':[list(x) for x in s.camera.data.view_frame(scene=s)],'aspect':[s.render.resolution_x,s.render.resolution_y,s.render.pixel_aspect_x,s.render.pixel_aspect_y]},'grounds':[{'name':o.name,'location':list(o.location),'scale':list(o.scale),'world':[list(r) for r in o.matrix_world]} for o in s.objects if o.get('sb_source_id')=='ground.mesh']}
'''
(p/'probe-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':b['liveBackup'],'code':code}}))
