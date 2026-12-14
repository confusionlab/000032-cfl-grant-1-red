import bpy,math
from mathutils import Matrix

def crowd_inputs(m):
 return {s.name:getattr(m.properties.inputs,s.identifier) for s in m.node_group.interface.items_tree if s.item_type=='SOCKET' and s.in_out=='INPUT'}

def camera_crowd(scene,source):
 old=next(m for m in source.modifiers if m.type=='NODES');settings={k:v.value for k,v in crowd_inputs(old).items()}
 group=old.node_group.copy();group.name='Running · Camera Ground Crowd';group['sb_camera_crowd']=1
 nodes,links=group.nodes,group.links
 for name in ['Scatter Surface','Surface Area','Population / Area','Distribute Points on Faces']:
  nodes.remove(nodes[name])
 def n(kind,name,x,y):
  o=nodes.new(kind);o.name=name;o.label=name;o.location=(x,y);o.width=180;return o
 def wire(a,out,b,inp):links.new(a.outputs[out],b.inputs[inp])
 inp=nodes['Controls']
 def socket(name,typ,default,lo=None,hi=None,description='',hide=False):
  p=group.interface.new_socket(name=name,in_out='INPUT',socket_type=typ);p.default_value=default;p.description=description;p.hide_in_modifier=hide
  if lo is not None:p.min_value=lo
  if hi is not None:p.max_value=hi
  return p
 for p in group.interface.items_tree:
  if p.item_type=='SOCKET' and p.in_out=='INPUT' and p.name in {'Population','Area Width','Area Depth'}:p.hide_in_modifier=True
 density=settings['Population']/max(.01,settings['Area Width']*settings['Area Depth'])
 specs=[('Density','NodeSocketFloat',density,.001,2.,'People per square meter near the camera.'),('View Distance','NodeSocketFloat',max(220.,scene.camera.data.clip_end+20),20.,1000.,'Populated floor radius. Keep this beyond the camera clipping distance.'),('Cell Spacing','NodeSocketFloat',2.4,.5,8.,'Stable floor cells. Lower for more possible crowd positions.'),('Distance Falloff','NodeSocketFloat',90.,10.,1000.,'Distance at which crowd density halves.'),('Floor Height','NodeSocketFloat',0.,-1000.,1000.,'Floor level for the grounded original people.'),('Frame Margin','NodeSocketFloat',1.35,1.,3.,'Extra population beyond the camera frame.')]
 interfaces={}
 for sp in specs:
  name,typ,value,lo,hi,description,*hide=sp;interfaces[name]=socket(name,typ,value,lo,hi,description,bool(hide and hide[0]))
 def m(op,name,x,y,a=None,b=None):
  o=n('ShaderNodeMath',name,x,y);o.operation=op
  for idx,v in enumerate([a,b]):
   if v is None:continue
   if isinstance(v,tuple):wire(v[0],v[1],o,idx)
   else:o.inputs[idx].default_value=v
  return o
 def v(op,name,x,y,a=None,b=None):
  o=n('ShaderNodeVectorMath',name,x,y);o.operation=op
  for idx,val in enumerate([a,b]):
   if val is None:continue
   if isinstance(val,tuple) and len(val)==2 and hasattr(val[0],'outputs'):wire(val[0],val[1],o,idx)
   else:o.inputs[idx].default_value=val
  return o
 camera_socket=group.interface.new_socket(name='Camera',in_out='INPUT',socket_type='NodeSocketObject');camera_socket.default_value=scene.camera;camera_socket.description='Running main camera; population follows its live transform and lens.'
 info=n('GeometryNodeObjectInfo','Camera world transform',-2600,1500);info.transform_space='ORIGINAL';wire(inp,'Camera',info,'Object')
 lens=n('GeometryNodeCameraInfo','Live camera lens and frame',-2850,2100);wire(inp,'Camera',lens,'Camera')
 projection=n('FunctionNodeSeparateMatrix','Actual camera projection',-2600,2100);wire(lens,'Projection Matrix',projection,'Matrix')
 halfw=m('DIVIDE','Actual half frame width',-2350,2100,1.,(projection,'Column 1 Row 1'))
 halfh=m('DIVIDE','Actual half frame height',-2100,2100,1.,(projection,'Column 2 Row 2'))

 cells=m('DIVIDE','Radius in floor cells',-2850,1100,(inp,'View Distance'),(inp,'Cell Spacing'))
 ceil=m('CEIL','Cover full radius',-2600,1100,(cells,0));twice=m('MULTIPLY','Grid intervals',-2350,1100,(ceil,0),2.)
 count=m('ADD','Odd grid vertex count',-2100,1100,(twice,0),1.)
 size=m('MULTIPLY','Stable grid span',-2100,900,(twice,0),(inp,'Cell Spacing'))
 grid=n('GeometryNodeMeshGrid','Camera floor cells',-1850,1100);wire(size,0,grid,'Size X');wire(size,0,grid,'Size Y');wire(count,0,grid,'Vertices X');wire(count,0,grid,'Vertices Y')
 cv=v('DIVIDE','Camera cell coordinate',-2600,700,(info,'Location'),(inp,'Cell Spacing'))
 cf=v('FLOOR','Snap to world floor cells',-2350,700,(cv,'Vector'))
 cm=v('MULTIPLY','Keep center on floor',-2100,700,(cf,'Vector'),(1,1,0))
 center=v('SCALE','Snapped camera center',-1850,700,(cm,'Vector'));wire(inp,'Cell Spacing',center,'Scale')
 transform=n('GeometryNodeTransform','Place floor grid',-1600,1100);wire(grid,'Mesh',transform,'Geometry');wire(center,'Vector',transform,'Translation')
 pos=n('GeometryNodeInputPosition','World point position',-1850,350)
 div=v('DIVIDE','World cell coordinate',-1600,350,(pos,'Position'),(inp,'Cell Spacing'))
 rounding=v('ADD','Cell rounding',-1370,350,(div,'Vector'),(.5,.5,.5));integer=v('FLOOR','Exact integer cell',-1140,350,(rounding,'Vector'))
 store=n('GeometryNodeStoreNamedAttribute','Remember stable world cell',-1370,1100);store.data_type='FLOAT_VECTOR';store.domain='POINT';store.inputs['Name'].default_value='cfl_world_cell';wire(transform,'Geometry',store,'Geometry');wire(integer,'Vector',store,'Value')
 cell=n('GeometryNodeInputNamedAttribute','Stable world cell',-1140,-50);cell.data_type='FLOAT_VECTOR';cell.inputs['Name'].default_value='cfl_world_cell'
 noise=n('ShaderNodeTexWhiteNoise','Stable cell random pattern',-900,-50);noise.noise_dimensions='4D';wire(cell,'Attribute',noise,'Vector');wire(inp,'Seed',noise,'W')
 shift=v('SUBTRACT','Centered cell jitter',-650,-50,(noise,'Color'),(.5,.5,.5));plane=v('MULTIPLY','Ground-plane jitter',-400,-50,(shift,'Vector'),(.8,.8,0))
 jitter=v('SCALE','Jitter within floor cell',-150,-50,(plane,'Vector'));wire(inp,'Cell Spacing',jitter,'Scale')
 base=v('SCALE','World cell floor position',-650,-300,(cell,'Attribute'));wire(inp,'Cell Spacing',base,'Scale')
 floor=n('ShaderNodeCombineXYZ','Floor level',-400,-450);wire(inp,'Floor Height',floor,'Z')
 place=v('ADD','Stable person origin',100,-50,(base,'Vector'),(jitter,'Vector'));height=v('ADD','Grounded person origin',350,-50,(place,'Vector'),(floor,'Vector'))
 setpos=n('GeometryNodeSetPosition','Fixed world crowd positions',-1100,1100);wire(store,'Geometry',setpos,'Geometry');wire(height,'Vector',setpos,'Position')
 points=n('GeometryNodeMeshToPoints','Floor placement points',-850,1100);points.mode='VERTICES';points.inputs['Radius'].default_value=0.;wire(setpos,'Geometry',points,'Mesh')
 identity=m('MULTIPLY','Stable world person ID',-650,-600,(noise,'Value'),10000000.)
 setid=n('GeometryNodeSetID','Preserve each person identity',-600,1100);wire(points,'Points',setid,'Geometry');wire(identity,0,setid,'ID')
 relative=v('SUBTRACT','Point from camera',600,-50,(pos,'Position'),(info,'Location'))
 inv=n('FunctionNodeInvertRotation','World to camera rotation',350,350);wire(info,'Rotation',inv,'Rotation')
 local=n('FunctionNodeRotateVector','Point in camera space',850,-50);wire(relative,'Vector',local,'Vector');wire(inv,'Rotation',local,'Rotation')
 xyz=n('ShaderNodeSeparateXYZ','Camera-space components',1100,-50);wire(local,'Vector',xyz,'Vector')
 depth=m('MULTIPLY','Forward distance',1350,-350,(xyz,'Z'),-1.)
 projection_depth=n('GeometryNodeSwitch','Perspective or orthographic frame',1350,1000);projection_depth.input_type='FLOAT';wire(lens,'Is Orthographic',projection_depth,'Switch');wire(depth,0,projection_depth,'False');projection_depth.inputs['True'].default_value=1.
 sx=m('DIVIDE','Actual horizontal lens shift',1350,450,(projection,'Column 3 Row 1'),(projection,'Column 1 Row 1'));sx3=m('MULTIPLY','Horizontal frame center',1600,450,(sx,0),(depth,0))
 sy=m('DIVIDE','Actual vertical lens shift',1350,700,(projection,'Column 3 Row 2'),(projection,'Column 2 Row 2'));sy3=m('MULTIPLY','Vertical frame center',1600,700,(sy,0),(depth,0))
 ox=m('DIVIDE','Orthographic horizontal center',1350,1250,(projection,'Column 4 Row 1'),(projection,'Column 1 Row 1'));oy=m('DIVIDE','Orthographic vertical center',1600,1250,(projection,'Column 4 Row 2'),(projection,'Column 2 Row 2'))
 cx=m('SUBTRACT','Horizontal optical center',1850,450,(sx3,0),(ox,0));cy=m('SUBTRACT','Vertical optical center',1850,700,(sy3,0),(oy,0))
 xx=m('SUBTRACT','Horizontal frame coordinate',2100,450,(xyz,'X'),(cx,0));yy=m('SUBTRACT','Vertical frame coordinate',2100,700,(xyz,'Y'),(cy,0))
 xabs=m('ABSOLUTE','Horizontal frame distance',2350,450,(xx,0));yabs=m('ABSOLUTE','Vertical frame distance',2350,700,(yy,0))
 hw=m('MULTIPLY','Frame half width',1600,150,(projection_depth,'Output'),(halfw,0));hv=m('MULTIPLY','Frame half height',1600,-100,(projection_depth,'Output'),(halfh,0))
 hw2=m('MULTIPLY','Horizontal safety margin',1850,150,(hw,0),(inp,'Frame Margin'));hv2=m('MULTIPLY','Vertical safety margin',1850,-100,(hv,0),(inp,'Frame Margin'))
 hw3=m('ADD','Keep people at frame edges',2100,150,(hw2,0),4.);hv3=m('ADD','Keep heads and foreground feet',2100,-100,(hv2,0),4.)
 xok=m('LESS_THAN','Inside horizontal view',2600,450,(xabs,0),(hw3,0));yok=m('LESS_THAN','Inside vertical view',2600,700,(yabs,0),(hv3,0));front=m('GREATER_THAN','In front of camera',1600,-350,(depth,0),0.)
 dist=v('LENGTH','Distance to camera',850,-650,(relative,'Vector'))
 far=m('LESS_THAN','Within populated floor',1100,-650,(dist,'Value'),(inp,'View Distance'));near=m('GREATER_THAN','Clear camera lens',1100,-900,(dist,'Value'),1.5)
 ratio=m('DIVIDE','Density distance falloff',1350,-1100,(dist,'Value'),(inp,'Distance Falloff'));sq=m('MULTIPLY','Squared distance falloff',1600,-1100,(ratio,0),(ratio,0));den=m('ADD','Density falloff divisor',1850,-1100,(sq,0),1.)
 area=m('MULTIPLY','One floor cell area',1350,-1400,(inp,'Cell Spacing'),(inp,'Cell Spacing'));prob=m('MULTIPLY','Near crowd probability',1600,-1400,(area,0),(inp,'Density'));prob2=m('DIVIDE','Distance-weighted population',2100,-1100,(prob,0),(den,0));fill=m('LESS_THAN','Keep populated floor cells',2350,-1100,(noise,'Value'),(prob2,0))
 boolean=[xok,yok,front,far,near,fill];allok=boolean[0]
 for i,nextok in enumerate(boolean[1:]):allok=m('MULTIPLY','Visible occupied cell '+str(i+1),2850+i*220,450,(allok,0),(nextok,0))
 notok=m('LESS_THAN','Discard unused floor cells',4000,450,(allok,0),.5)
 delete=n('GeometryNodeDeleteGeometry','Camera-populated floor',-350,1100);delete.domain='POINT';wire(setid,'Geometry',delete,'Geometry');wire(notok,0,delete,'Selection')
 wire(delete,'Geometry',nodes['Instance on Points'],'Points');wire(delete,'Geometry',nodes['Export Placement Points'],'Points')
 stableid=n('GeometryNodeInputID','Stable crowd ID',300,-1000);wire(stableid,'ID',nodes['cfl_agent_id'],'Value')
 # Keep the original instancing, variants, materials, size and facing controls.
 collection=bpy.data.collections.new('Running · Camera Crowd');scene.collection.children.link(collection)
 obj=bpy.data.objects.new('Running.Crowd.CameraPopulation',bpy.data.meshes.new('Running.CameraCrowd.Controller'));collection.objects.link(obj)
 obj['custom_paint_layer']=3;obj['sb_source_id']='crowd.scatter';obj['sb_camera_population']=True
 mod=obj.modifiers.new('Shot.Camera Crowd','NODES');mod.node_group=group
 for name,value in settings.items():crowd_inputs(mod)[name].value=value
 for sp in specs:crowd_inputs(mod)[sp[0]].value=sp[2]
 crowd_inputs(mod)['Camera'].value=scene.camera
 obj['purpose']='Running crowd automatically fills the camera-visible floor. Density, View Distance, Seed and appearance are in Shot.Camera Crowd. Stable world positions; original person assets.'
 return obj,mod
