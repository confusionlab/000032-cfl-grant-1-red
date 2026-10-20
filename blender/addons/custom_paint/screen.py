"""Bind camera calibration and stable layer membership to the shared screen engine."""
import bpy

def bind_scene(scene):
    from .settings import same
    if not scene.camera or not hasattr(scene,'paint_filter'):return
    camera=scene.camera;orthographic=camera.data.type=='ORTHO'
    frame=camera.data.view_frame(scene=scene)
    xy=[(v.x,v.y) if orthographic else (v.x/-v.z,v.y/-v.z) for v in frame]
    xmin=min(v[0] for v in xy);ymin=min(v[1] for v in xy)
    size=(max(v[0] for v in xy)-xmin,max(v[1] for v in xy)-ymin,0.)
    aspect=scene.render.resolution_x*scene.render.pixel_aspect_x/(scene.render.resolution_y*scene.render.pixel_aspect_y)
    from . import roi
    region=roi.bounds(scene)
    region_values={'Viewport Region':bool(getattr(scene,'custom_paint_roi_enabled',False)),'Viewport Region Min':(region[0],region[1],0.),'Viewport Region Max':(region[2],region[3],0.)}
    for index,layer in enumerate(scene.paint_filter.layers):
        if not layer.effect_object:continue
        mod=layer.get_modifier()
        values={'Screen Camera':camera,'Screen Frame Min':(xmin,ymin,0.),'Screen Frame Size':size,'Screen Aspect':aspect,'Screen Orthographic':orthographic,'Screen Layer ID':index+1,'Screen Background':layer.effect_object.get('cfl_paint_role')=='Background','Screen Paint Depth':max(.25,camera.data.clip_start*1.2)}
        values.update(region_values)
        changed=False
        for socket in mod.node_group.interface.items_tree:
            if getattr(socket,'in_out',None)!='INPUT' or socket.name not in values:continue
            entry=getattr(mod.properties.inputs,socket.identifier,None)
            if entry is None:continue
            current=entry.value;value=values[socket.name]
            try:current=tuple(current)
            except TypeError:pass
            if not same(current,value):entry.value=value;changed=True
        if changed:layer.effect_object.update_tag()
