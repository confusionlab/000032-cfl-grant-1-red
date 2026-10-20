"""Viewport-only camera paint region. Native GN rejects seeds before growth."""
import bpy, math
from mathutils import Vector
from bpy_extras.view3d_utils import location_3d_to_region_2d

_overlay = None
_setting = False

def bounds(scene):
    raw = tuple(getattr(scene, 'custom_paint_roi_bounds', (.2,.15,.43,.88)))
    return (min(raw[0],raw[2]), min(raw[1],raw[3]), max(raw[0],raw[2]), max(raw[1],raw[3]))

def changed(scene, context):
    if _setting:return
    from . import screen
    screen.bind_scene(scene)
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D': area.tag_redraw()

def set_region(scene, rectangle, enabled=True):
    global _setting
    if len(rectangle) != 4 or any(isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) for v in rectangle):
        raise TypeError('Expected four finite numeric coordinates')
    x0,y0,x1,y1=rectangle
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError('Region must have positive size inside the camera frame (0..1)')
    # Use RNA storage and bind only once after both properties are updated.
    _setting=True
    try:
        scene.custom_paint_roi_bounds=rectangle
        scene.custom_paint_roi_enabled=bool(enabled)
    finally:_setting=False
    changed(scene, None)

def camera_rectangle(context, region=None):
    region=region or context.region
    space=context.space_data
    if space.type!='VIEW_3D' or space.region_3d.view_perspective!='CAMERA' or not context.scene.camera:return None
    camera=space.camera or context.scene.camera
    if camera != context.scene.camera:return None
    points=[location_3d_to_region_2d(region,space.region_3d,camera.matrix_world @ v) for v in camera.data.view_frame(scene=context.scene)]
    if any(p is None for p in points):return None
    return min(p.x for p in points),min(p.y for p in points),max(p.x for p in points),max(p.y for p in points)

def screen_rectangle(context, rectangle, region=None):
    frame=camera_rectangle(context,region)
    if not frame:return None
    x0,y0,x1,y1=frame;a,b,c,d=rectangle
    return (x0+a*(x1-x0),y0+b*(y1-y0),x0+c*(x1-x0),y0+d*(y1-y0))

def draw_box(rectangle, color=(1,.6,.08,1)):
    import gpu
    from gpu_extras.batch import batch_for_shader
    x0,y0,x1,y1=rectangle
    shader=gpu.shader.from_builtin('UNIFORM_COLOR')
    batch=batch_for_shader(shader,'LINE_STRIP',{'pos':[(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)]})
    gpu.state.blend_set('ALPHA');gpu.state.line_width_set(2)
    try:shader.bind();shader.uniform_float('color',color);batch.draw(shader)
    finally:gpu.state.line_width_set(1);gpu.state.blend_set('NONE')

def overlay():
    c=bpy.context
    if not c.scene or not getattr(c.scene,'custom_paint_roi_enabled',False):return
    rect=screen_rectangle(c,bounds(c.scene))
    if rect:draw_box(rect)

class CUSTOMPAINT_OT_DrawRegion(bpy.types.Operator):
    bl_idname='custom_paint.draw_region';bl_label='Draw region';bl_options={'UNDO'}
    bl_description='Drag a viewport paint region in the active camera view; final renders stay full frame'
    @classmethod
    def poll(cls,context):
        valid=context.area and context.area.type=='VIEW_3D' and context.space_data.region_3d.view_perspective=='CAMERA' and context.scene.camera and (context.space_data.camera or context.scene.camera)==context.scene.camera
        if not valid:cls.poll_message_set('Use the active scene camera view first (Numpad 0)')
        return bool(valid)
    def invoke(self,context,event):
        self.area=context.area;self.region=next(r for r in self.area.regions if r.type=='WINDOW')
        self.frame=camera_rectangle(context,self.region);self.start=None;self.end=None
        if not self.frame:return {'CANCELLED'}
        self.handler=bpy.types.SpaceView3D.draw_handler_add(self.draw_overlay,(), 'WINDOW','POST_PIXEL')
        self.area.header_text_set('Custom Paint: drag a rectangle. Esc / right click cancels.')
        context.window.cursor_modal_set('CROSSHAIR');context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def draw_overlay(self):
        if bpy.context.area==self.area and self.start and self.end:draw_box((*self.start,*self.end))
    def finish(self,context):
        bpy.types.SpaceView3D.draw_handler_remove(self.handler,'WINDOW')
        self.area.header_text_set(None);context.window.cursor_modal_restore();self.area.tag_redraw()
    def modal(self,context,event):
        point=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
        if event.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'}:
            self.finish(context);return {'CANCELLED'}
        if event.type=='LEFTMOUSE' and event.value=='PRESS':self.start=point;self.end=point
        elif event.type=='MOUSEMOVE' and self.start:self.end=point
        elif event.type=='LEFTMOUSE' and event.value=='RELEASE' and self.start:
            self.end=point;x0,y0,x1,y1=self.frame
            if abs(point[0]-self.start[0])<4 or abs(point[1]-self.start[1])<4:
                self.finish(context);return {'CANCELLED'}
            values=(max(0,min(1,(min(self.start[0],point[0])-x0)/(x1-x0))),max(0,min(1,(min(self.start[1],point[1])-y0)/(y1-y0))),max(0,min(1,(max(self.start[0],point[0])-x0)/(x1-x0))),max(0,min(1,(max(self.start[1],point[1])-y0)/(y1-y0))))
            self.finish(context)
            try:set_region(context.scene,values)
            except ValueError:return {'CANCELLED'}
            return {'FINISHED'}
        self.area.tag_redraw();return {'RUNNING_MODAL'}

class CUSTOMPAINT_OT_VisibleRegion(bpy.types.Operator):
    bl_idname='custom_paint.visible_region';bl_label='Use visible area';bl_options={'UNDO'}
    bl_description='Generate paint only in the part of the active camera frame visible in this viewport'
    @classmethod
    def poll(cls,context):return CUSTOMPAINT_OT_DrawRegion.poll(context)
    def execute(self,context):
        region=next(r for r in context.area.regions if r.type=='WINDOW');frame=camera_rectangle(context,region)
        x0,y0,x1,y1=frame
        left,right=0,region.width
        for panel in context.area.regions:
            if panel.type not in {'UI','TOOLS'} or panel.width<=1:continue
            if panel.x<=region.x+1:left=max(left,panel.x+panel.width-region.x)
            if panel.x+panel.width>=region.x+region.width-1:right=min(right,panel.x-region.x)
        visible=(max(0,min(1,(left-x0)/(x1-x0))),max(0,min(1,-y0/(y1-y0))),max(0,min(1,(right-x0)/(x1-x0))),max(0,min(1,(region.height-y0)/(y1-y0))))
        try:set_region(context.scene,visible)
        except ValueError:self.report({'WARNING'},'Camera frame is outside the viewport');return {'CANCELLED'}
        return {'FINISHED'}

class CUSTOMPAINT_OT_ClearRegion(bpy.types.Operator):
    bl_idname='custom_paint.clear_region';bl_label='Full frame';bl_options={'UNDO'}
    def execute(self,context):context.scene.custom_paint_roi_enabled=False;return {'FINISHED'}

def draw(layout,context):
    header,body=layout.panel('custom_paint_viewport_region',default_closed=False)
    header.label(text='Viewport paint region',icon='SELECT_SET')
    if not body:return
    body.prop(context.scene,'custom_paint_roi_enabled',text='Limit stroke generation')
    row=body.row(align=True);row.operator('custom_paint.draw_region',icon='SELECT_SET');row.operator('custom_paint.clear_region',text='Full frame',icon='X')
    body.operator('custom_paint.visible_region',icon='ZOOM_IN')
    if context.scene.custom_paint_roi_enabled:
        a,b,c,d=bounds(context.scene);body.label(text='Region: %.1f%% of frame'%((c-a)*(d-b)*100))
    body.label(text='Camera view only. Renders always use full paint.')
    body.label(text='Whole strokes include a protective margin.')
    header,body=layout.panel('custom_paint_viewport_display',default_closed=True)
    header.label(text='Viewport display')
    if body:
        body.prop(context.scene.render,'preview_pixel_size',text='Pixel size')
        body.prop(context.scene.eevee,'taa_samples',text='Refinement samples')
        body.label(text='Viewport only; final-render samples are separate.')

classes=[CUSTOMPAINT_OT_DrawRegion,CUSTOMPAINT_OT_VisibleRegion,CUSTOMPAINT_OT_ClearRegion]
def register():
    global _overlay
    bpy.types.Scene.custom_paint_roi_enabled=bpy.props.BoolProperty(name='Viewport paint region',default=False,update=changed,description='Skip stroke generation outside a camera region in the viewport; render paint is unaffected')
    bpy.types.Scene.custom_paint_roi_bounds=bpy.props.FloatVectorProperty(name='Paint region',size=4,min=0,max=1,default=(.2,.15,.43,.88),update=changed)
    for cls in classes:bpy.utils.register_class(cls)
    if not bpy.app.background:_overlay=bpy.types.SpaceView3D.draw_handler_add(overlay,(),'WINDOW','POST_PIXEL')
def unregister():
    global _overlay
    if _overlay is not None:bpy.types.SpaceView3D.draw_handler_remove(_overlay,'WINDOW');_overlay=None
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
    del bpy.types.Scene.custom_paint_roi_enabled;del bpy.types.Scene.custom_paint_roi_bounds
