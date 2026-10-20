"""One camera-space silhouette/depth/normal guide shared by a scene's paint layers."""
import bpy,math,time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy.app.handlers import persistent
from . import settings

_busy=False
_dirty=set()
_keys={}
_sources={}

def source_objects(scene):
    result=[];seen=set()
    for index,layer in enumerate(scene.paint_filter.layers):
        if not layer.collection:continue
        role=layer.effect_object.get('cfl_paint_role',layer.name) if layer.effect_object else layer.name
        for obj in layer.collection.all_objects:
            if obj.type=='MESH' and obj.as_pointer() not in seen:
                seen.add(obj.as_pointer());result.append((obj,index+1,role!='Background'))
    return result

def ensure_setup(scene):
    guide=scene.get('cfl_contour_guide')
    if guide and guide.name in bpy.data.objects and guide.get('cfl_guide_owner') in (None,scene):
        if guide.get('cfl_guide_owner')!=scene:guide['cfl_guide_owner']=scene
        return guide
    col=bpy.data.collections.new('Custom Paint Guides - '+scene.name)
    parent=scene.paint_filter.addon_collection or scene.collection
    parent.children.link(col)
    mesh=bpy.data.meshes.new('CustomPaint.ContourField.'+scene.name)
    guide=bpy.data.objects.new('CustomPaint.ContourGuide.'+scene.name,mesh);col.objects.link(guide)
    guide.hide_render=True;guide.display_type='WIRE'
    # Publish ownership before updating the depsgraph: handlers can re-enter setup.
    guide['cfl_internal_guide']=True;guide['cfl_guide_owner']=scene;scene['cfl_contour_guide']=guide
    for view_layer in scene.view_layers:
        view_layer.update();guide.hide_set(True,view_layer=view_layer)
    _dirty.add(scene.as_pointer())
    return guide

def nearest_field(edge,aspect):
    """Exact nearest boundary on a bounded raster; batch to bound temporary memory."""
    h,w=edge.shape
    yy,xx=np.mgrid[0:h,0:w];coordinates=np.stack((xx,yy),axis=-1).reshape(-1,2).astype(np.float32)
    boundaries=np.argwhere(edge)[:,::-1].astype(np.float32)
    scale=np.array((1.2*aspect/max(1,w-1),1.2/max(1,h-1)),dtype=np.float32)
    coordinates*=scale;boundaries*=scale
    if len(boundaries)==0:
        return np.full((h,w),10.,dtype=np.float32),np.zeros((h,w,2),dtype=np.float32)
    closest=np.empty_like(coordinates);distance=np.empty(len(coordinates),dtype=np.float32)
    # Physical raster cells are square in the image plane.
    for start in range(0,len(coordinates),192):
        points=coordinates[start:start+192]
        delta=points[:,None,:]-boundaries[None,:,:]
        squared=np.einsum('ijk,ijk->ij',delta,delta)
        ids=np.argmin(squared,axis=1)
        closest[start:start+len(points)]=boundaries[ids]
        distance[start:start+len(points)]=np.sqrt(squared[np.arange(len(points)),ids])
    return distance.reshape(h,w),(coordinates-closest).reshape(h,w,2)

def edges_of(labels):
    edge=np.zeros(labels.shape,dtype=bool)
    different=labels[:,1:]!=labels[:,:-1];edge[:,1:]|=different;edge[:,:-1]|=different
    different=labels[1:]!=labels[:-1];edge[1:]|=different;edge[:-1]|=different
    return edge

def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-8)

def smooth_linefield(v,passes=2):
    # Double angles smooth an unoriented direction without cancellation at sign flips.
    u=unit(v);double=np.stack((u[...,0]**2-u[...,1]**2,2*u[...,0]*u[...,1]),axis=-1)
    for _ in range(passes):
        padded=np.pad(double,((1,1),(1,1),(0,0)),mode='edge')
        double=sum(padded[dy:dy+len(v),dx:dx+v.shape[1]] for dy in range(3) for dx in range(3))/9
    angle=.5*np.arctan2(double[...,1],double[...,0])
    return np.stack((np.cos(angle),np.sin(angle)),axis=-1)

def rebuild(scene,depsgraph=None):
    global _busy
    if _busy or not scene.camera or scene.library or not scene.paint_filter.layers:return
    if not any(settings.effective(scene,l).get('Contour Guide',True) or settings.effective(scene,l).get('Consistent Screen Strokes',False) for l in scene.paint_filter.layers if l.effect_object):return
    _busy=True;start=time.perf_counter()
    try:
        guide=ensure_setup(scene)
        dg=depsgraph or bpy.context.evaluated_depsgraph_get()
        sources=source_objects(scene)
        _sources[scene.as_pointer()]={o.as_pointer() for o,_,_ in sources}|{o.data.as_pointer() for o,_,_ in sources}
        resolution=max(settings.effective(scene,l).get('Contour Resolution',160) for l in scene.paint_filter.layers if l.effect_object)
        width=max(64,min(192,int(resolution)))
        aspect=scene.render.resolution_x*scene.render.pixel_aspect_x/(scene.render.resolution_y*scene.render.pixel_aspect_y)
        height=max(32,round(width/aspect))
        if height>192:height=192;width=max(32,round(height*aspect))
        vertices=[];triangles=[];face_labels=[];face_foreground=[]
        for obj,label,foreground in sources:
            evaluated=obj.evaluated_get(dg);mesh=evaluated.data
            if not mesh.vertices:continue
            mesh.calc_loop_triangles()
            coords=np.empty(len(mesh.vertices)*3,dtype=np.float32);mesh.vertices.foreach_get('co',coords)
            coords=coords.reshape(-1,3)
            matrix=np.array(evaluated.matrix_world,dtype=np.float32)
            world=coords@matrix[:3,:3].T+matrix[:3,3]
            ids=np.empty(len(mesh.loop_triangles)*3,dtype=np.int32);mesh.loop_triangles.foreach_get('vertices',ids)
            ids=ids.reshape(-1,3)+len(vertices)
            vertices.extend(map(tuple,world));triangles.extend(map(tuple,ids))
            face_labels.extend([label]*len(ids));face_foreground.extend([foreground]*len(ids))
        if not triangles:return
        tree=BVHTree.FromPolygons(vertices,triangles,all_triangles=True)
        camera=scene.camera;matrix=camera.matrix_world;rotation=np.array(matrix.to_3x3().normalized(),dtype=np.float32)
        origin=matrix.translation
        frame=camera.data.view_frame(scene=scene)
        orthographic=camera.data.type=='ORTHO'
        if orthographic:
            xmin,xmax=min(v.x for v in frame),max(v.x for v in frame);ymin,ymax=min(v.y for v in frame),max(v.y for v in frame)
        else:
            xmin,xmax=min(v.x/-v.z for v in frame),max(v.x/-v.z for v in frame);ymin,ymax=min(v.y/-v.z for v in frame),max(v.y/-v.z for v in frame)
        labels=np.zeros((height,width),dtype=np.int32);foreground=np.zeros((height,width),dtype=bool)
        normals=np.zeros((height,width,3),dtype=np.float32);depth=np.full((height,width),camera.data.clip_end,dtype=np.float32)
        us=np.linspace(-.1,1.1,width);vs=np.linspace(-.1,1.1,height)
        for row,v in enumerate(vs):
            for col,u in enumerate(us):
                local=Vector((xmin+(xmax-xmin)*u,ymin+(ymax-ymin)*v,-1))
                if orthographic:
                    ray_origin=matrix@Vector((local.x,local.y,0));direction=matrix.to_3x3()@Vector((0,0,-1))
                else:ray_origin=origin;direction=matrix.to_3x3()@local.normalized()
                hit,normal,index,distance=tree.ray_cast(ray_origin,direction,camera.data.clip_end)
                if index is not None:
                    labels[row,col]=face_labels[index];foreground[row,col]=face_foreground[index]
                    normals[row,col]=normal;depth[row,col]=distance
        edge=edges_of(labels)
        # Visible depth steps and strong surface-normal changes also guide strokes within forms.
        for axis in [0,1]:
            shifted=np.roll(normals,1,axis=axis);other=np.roll(labels,1,axis=axis)
            sharp=(np.sum(normals*shifted,axis=-1)<.55)&(labels==other)&(labels>0)
            relative=np.abs(depth-np.roll(depth,1,axis=axis))/np.maximum(depth,.01)
            feature=sharp|((relative>.12)&(labels==other)&(labels>0))
            if axis==0:feature[0]=False
            else:feature[:,0]=False
            edge|=feature
        distance,_=nearest_field(edge,aspect)
        spacing=(1.2/max(1,height-1),1.2*aspect/max(1,width-1))
        gy,gx=np.gradient(distance,*spacing)
        tangent=smooth_linefield(np.stack((-gy,gx),axis=-1))
        actor_distance,_=nearest_field(edges_of(foreground.astype(np.int32)),aspect)
        signed_actor=np.where(foreground,-actor_distance,actor_distance)
        ay,ax=np.gradient(signed_actor,*spacing)
        outward=unit(np.stack((ax,ay),axis=-1))
        # Convert pixel-plane directions to world vectors; all layers read the same field.
        def world_vector(v):
            local=np.concatenate((v,np.zeros((*v.shape[:-1],1),dtype=np.float32)),axis=-1)
            return local@rotation.T
        surface_camera=normals@rotation
        surface=unit(np.stack((-surface_camera[...,1],surface_camera[...,0]),axis=-1))
        certainty=np.minimum(1,np.linalg.norm(surface_camera[...,:2],axis=-1)*2)
        coords=[(float(u),float(v),0) for v in vs for u in us]
        faces=[(r*width+c,r*width+c+1,(r+1)*width+c+1,(r+1)*width+c) for r in range(height-1) for c in range(width-1)]
        mesh=guide.data;mesh.clear_geometry();mesh.from_pydata(coords,[],faces)
        def attribute(name,kind,values):
            existing=mesh.attributes.get(name)
            if existing:mesh.attributes.remove(existing)
            item=mesh.attributes.new(name,kind,'POINT')
            item.data.foreach_set('vector' if kind=='FLOAT_VECTOR' else 'value',np.asarray(values,dtype=np.int32 if kind=='INT' else np.float32).reshape(-1))
        attribute('cfl_contour_tangent','FLOAT_VECTOR',world_vector(tangent))
        attribute('cfl_contour_distance','FLOAT',distance)
        attribute('cfl_actor_distance','FLOAT',signed_actor)
        attribute('cfl_contour_outward','FLOAT_VECTOR',world_vector(outward))
        attribute('cfl_surface_tangent','FLOAT_VECTOR',world_vector(surface))
        attribute('cfl_surface_certainty','FLOAT',certainty)
        attribute('cfl_visible_depth','FLOAT',depth)
        attribute('cfl_visible_object','FLOAT',labels)
        attribute('cfl_guide_width','INT',np.full((height,width),width))
        attribute('cfl_guide_height','INT',np.full((height,width),height))
        face_layer=mesh.attributes.get('cfl_visible_layer')
        if face_layer:mesh.attributes.remove(face_layer)
        face_layer=mesh.attributes.new('cfl_visible_layer','INT','FACE')
        face_layer.data.foreach_set('value',labels[:-1,:-1].astype(np.int32).reshape(-1))
        mesh.update();mesh.update_tag();guide.update_tag(refresh={'DATA'})
        from . import screen
        screen.bind_scene(scene)
        # Blender 5.2 caches Object/Collection Info evaluations across ID-property bindings.
        # Explicitly invalidate the shared tree after publishing the new coverage field.
        for node_group in {layer.get_modifier().node_group for layer in scene.paint_filter.layers if layer.effect_object}:node_group.update_tag()
        scene['cfl_contour_status']='%d x %d; %d visible contour samples'%(width,height,int(edge.sum()))
        scene['cfl_contour_seconds']=time.perf_counter()-start
        scene['cfl_contour_frame']=scene.frame_current
        scene['cfl_contour_generation']=scene.get('cfl_contour_generation',0)+1
        if 'cfl_contour_error' in scene:del scene['cfl_contour_error']
        _keys[scene.as_pointer()]=signature(scene)
        _dirty.discard(scene.as_pointer())
    finally:_busy=False

def signature(scene):
    camera=scene.camera
    if not camera:return None
    sources=tuple((o.as_pointer(),o.data.as_pointer(),len(o.data.vertices),len(o.data.polygons),tuple(round(v,6) for row in o.matrix_world for v in row),label,foreground) for o,label,foreground in source_objects(scene))
    return (scene.frame_current,tuple(round(v,6) for row in camera.matrix_world for v in row),camera.data.type,camera.data.lens,camera.data.sensor_width,camera.data.sensor_height,camera.data.sensor_fit,camera.data.ortho_scale,camera.data.shift_x,camera.data.shift_y,camera.data.clip_end,scene.render.resolution_x,scene.render.resolution_y,scene.render.pixel_aspect_x,scene.render.pixel_aspect_y,max(settings.effective(scene,l).get('Contour Resolution',160) for l in scene.paint_filter.layers if l.effect_object),sources)

def ensure_current(scene,depsgraph=None,force=False):
    if not scene.get('cfl_paint_registry_version') or not scene.paint_filter.layers:return
    if force or scene.as_pointer() in _dirty or _keys.get(scene.as_pointer())!=signature(scene):rebuild(scene,depsgraph)

@persistent
def changed(scene,depsgraph):
    if _busy or not scene.camera or not scene.get('cfl_paint_registry_version'):return
    ids=_sources.get(scene.as_pointer(),set())
    for update in depsgraph.updates:
        item=update.id.original
        if item.as_pointer() in ids or item==scene.camera or item==scene.camera.data:
            _dirty.add(scene.as_pointer());break

@persistent
def frame_changed(scene,depsgraph=None):
    from . import interaction
    if not _busy and not interaction.is_transforming() and not interaction.is_paused(scene):ensure_current(scene,depsgraph)

@persistent
def preparing(scene,*args):
    from . import interaction
    interaction.resume()
    if not _busy:ensure_current(scene)

def poll():
    try:
        scene=bpy.context.scene
        from . import interaction
        if bpy.context.window_manager.is_interface_locked or interaction.is_transforming() or interaction.is_paused(scene):return .2
        if scene and not _busy:ensure_current(scene)
    except Exception as ex:
        if bpy.context.scene:bpy.context.scene['cfl_contour_error']=str(ex)
        print('Custom Paint contour guide:',ex)
    return .4

def register():
    bpy.app.handlers.depsgraph_update_post.append(changed)
    bpy.app.handlers.frame_change_post.append(frame_changed)
    bpy.app.handlers.render_pre.append(preparing)
    bpy.app.handlers.load_post.append(loaded)
    bpy.app.timers.register(poll,first_interval=1,persistent=True)

@persistent
def loaded(*args):
    _keys.clear();_dirty.clear();_sources.clear()

def unregister():
    if bpy.app.timers.is_registered(poll):bpy.app.timers.unregister(poll)
    for handlers,function in [(bpy.app.handlers.depsgraph_update_post,changed),(bpy.app.handlers.frame_change_post,frame_changed),(bpy.app.handlers.render_pre,preparing),(bpy.app.handlers.load_post,loaded)]:
        if function in handlers:handlers.remove(function)
