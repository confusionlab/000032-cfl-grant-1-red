import bpy,json
from pathlib import Path
from bpy.app.handlers import persistent
from . import settings,updates,roi

META=json.loads((Path(__file__).parent/'settings_metadata.json').read_text(encoding='utf8'))
_busy=False
_last_state=None
_last_mtime=None
ERROR=''
COMMON={'Feature Fit','Oil Edge Firmness','Spill Balance','Fill Coverage','Coverage Detail','Consistent Screen Strokes','Contour Guide','Contour Strength','Contour Radius','Surface Flow','Contour Clearance','Contour Avoidance','Contour Resolution','Random Seed Per Frame','Viewport Density','Render Density','Min Stroke Length','Max Stroke Length','Min Stroke Width','Max Stroke Width','Brush Contrast','Hue Vairation','Saturation Variation','Value Variation','Bump Strength','Canvas Strength'}

def active(scene):
    return scene.paint_filter.get_active_layer()

def values_for_scope(scene,layer,scope):
    return updates.values(scene,layer,scope)

EDITORS={'custom_paint_project':'GLOBAL','custom_paint_scene':'SCENE','custom_paint_layer':'LAYER','custom_paint_profile':'PROFILE'}

def editor_scope(editor):
    scene=editor.id_data
    for name,scope in EDITORS.items():
        if editor.as_pointer()==getattr(scene,name).as_pointer():return scope
    return editor.scope # Backward-compatible scripting adapter.

def scope_values(scene,layer,scope):
    values=updates.values(scene,layer,'GLOBAL')
    if scope in {'PROFILE','LAYER'}:values.update(updates.values(scene,layer,'PROFILE'))
    if scope=='LAYER':values.update(updates.values(scene,layer,'SCENE'))
    values.update(values_for_scope(scene,layer,scope))
    return values

def refresh(scene):
    global _busy
    if not hasattr(scene,'custom_paint'):return
    layer=active(scene)
    if not layer:return
    was_busy=_busy;_busy=True
    try:
        for name in ['custom_paint',*EDITORS]:
            editor=getattr(scene,name);scope=editor_scope(editor)
            values=scope_values(scene,layer,scope)
            for item in META:
                if item['type']=='NodeSocketMenu':continue
                name='p_'+item['identifier']
                if not settings.same(getattr(editor,name),values[item['label']]):setattr(editor,name,values[item['label']])
    finally:_busy=was_busy

def changed(item):
    def update(self,context):
        if _busy:return
        scene=self.id_data;layer=active(scene)
        if not layer:return
        value=getattr(self,'p_'+item['identifier'])
        if not isinstance(value,(bool,int,float,str)):value=list(value)
        scope=editor_scope(self)
        if not bpy.app.background and scene.custom_paint_update_mode!='LIVE':updates.queue(scene,layer,item['label'],value,scope)
        elif scope=='GLOBAL':settings.set_global(item['label'],value)
        elif scope=='PROFILE':settings.set_profile(settings.profile(layer),item['label'],value)
        else:settings.set_override(scene,layer,item['label'],value,scope)
        refresh(scene)
    return update

def scope_changed(self,context):refresh(self.id_data)

def mode_changed(self,context):
    if self.custom_paint_update_mode=='LIVE':updates.flush()
    else:updates.schedule()
    refresh(self)

class CUSTOMPAINT_OT_ApplyPending(bpy.types.Operator):
    bl_idname='custom_paint.apply_pending';bl_label='Update paint';bl_options={'UNDO'}
    automatic:bpy.props.BoolProperty(default=False,options={'HIDDEN','SKIP_SAVE'})
    def execute(self,context):
        updates.flush(automatic=self.automatic);refresh(context.scene);return {'FINISHED'}

class CUSTOMPAINT_OT_DiscardPending(bpy.types.Operator):
    bl_idname='custom_paint.discard_pending';bl_label='Discard pending edits';bl_options={'UNDO'}
    def execute(self,context):updates.discard();refresh(context.scene);return {'FINISHED'}

class CUSTOMPAINT_PG_Editor(bpy.types.PropertyGroup):
    scope:bpy.props.EnumProperty(name='Edit',items=[('GLOBAL','Global defaults','Shared foundation for every scene'),('PROFILE','Layer profile','Shared foreground or background variation'),('SCENE','This scene','Override this scene only'),('LAYER','This layer','Override the selected layer only')],default='LAYER',update=scope_changed)
    advanced:bpy.props.BoolProperty(name='All settings',default=False)

for item in META:
    kind=item['type'];kw={'name':item['label'].replace('Vairation','Variation'),'description':item.get('description',''),'update':changed(item),'default':item['value']}
    if kind=='NodeSocketMenu':continue
    if kind=='NodeSocketBool':prop=bpy.props.BoolProperty(**kw)
    elif kind=='NodeSocketInt':
        kw.update(min=max(-2147483648,int(item.get('min_value',-2147483648))),max=min(2147483647,int(item.get('max_value',2147483647))))
        prop=bpy.props.IntProperty(**kw)
    elif kind=='NodeSocketColor':prop=bpy.props.FloatVectorProperty(size=4,subtype='COLOR',min=0,max=1,**kw)
    else:
        kw.update(min=max(-1e20,item.get('min_value',-1e20)),max=min(1e20,item.get('max_value',1e20)))
        prop=bpy.props.FloatProperty(precision=3,**kw)
    CUSTOMPAINT_PG_Editor.__annotations__['p_'+item['identifier']]=prop

class CUSTOMPAINT_OT_Inherit(bpy.types.Operator):
    bl_idname='custom_paint.inherit';bl_label='Inherit setting';bl_options={'UNDO'}
    key:bpy.props.StringProperty()
    scope:bpy.props.StringProperty(default='')
    def execute(self,context):
        s=context.scene;l=active(s);scope=self.scope or s.custom_paint.scope
        if not bpy.app.background and s.custom_paint_update_mode!='LIVE':updates.queue(s,l,self.key,None,scope)
        elif scope=='PROFILE':settings.set_profile(settings.profile(l),self.key,None)
        elif scope in {'SCENE','LAYER'}:settings.set_override(s,l,self.key,None,scope)
        refresh(s);return {'FINISHED'}

class CUSTOMPAINT_OT_Sync(bpy.types.Operator):
    bl_idname='custom_paint.sync';bl_label='Reload shared defaults'
    def execute(self,context):updates.flush();settings.load(True);settings.sync_all();refresh(context.scene);return {'FINISHED'}

class CUSTOMPAINT_OT_RebuildGuide(bpy.types.Operator):
    bl_idname='custom_paint.rebuild_guide';bl_label='Rebuild view guide'
    def execute(self,context):
        from . import guides
        guides.ensure_current(context.scene,force=True)
        return {'FINISHED'}

class CUSTOMPAINT_OT_Capture(bpy.types.Operator):
    bl_idname='custom_paint.capture';bl_label='Keep modifier edits as layer overrides';bl_options={'UNDO'}
    def execute(self,context):
        changed=settings.capture_layer(context.scene,active(context.scene));refresh(context.scene)
        self.report({'INFO'},'Captured %d changed settings'%len(changed));return {'FINISHED'}

GROUPS=[
 ('density','Density and quality',{'Consistent Screen Strokes','Fill Coverage','Coverage Detail','Density Threshold','Viewport Density','Render Density','Random Seed Per Frame','Seed','Smooth Iterations','Curve Detail Level'},False),
 ('stroke','Stroke shape',{'Feature Fit','Spill Balance','Min Stroke Length','Max Stroke Length','Length Threshold','Min Stroke Width','Max Stroke Width','Width Threshold','Min Stroke Opacity','Max Stroke Opacity','Opacity Threshold','Min/Max Threshold','Align Curve Direction','Wrapping','Straighten','Direction Factor','Directional Flow'},False),
 ('texture','Texture and color',{'Oil Edge Firmness','Brush Contrast','Hue Vairation','Saturation Variation','Value Variation','Bump Strength','Canvas Strength','Canvas Scale','Canvas Color','Light Strength'},False),
 ('contour','Shared contour flow',{'Contour Guide','Contour Strength','Contour Radius','Surface Flow','Contour Clearance','Contour Avoidance','Contour Resolution'},True),
]

def draw_scope(layout,scene,scope,editor_name):
    layer=active(scene)
    if not layer:return
    editor=getattr(scene,editor_name);specific=values_for_scope(scene,layer,scope)
    def draw_item(body,item):
        row=body.row(align=True);row.prop(editor,'p_'+item['identifier'],slider=item['label'] in {'Spill Balance','Feature Fit','Oil Edge Firmness'})
        if scope!='GLOBAL':
            if item['label'] in specific:
                op=row.operator('custom_paint.inherit',text='',icon='LOOP_BACK');op.key=item['label'];op.scope=scope
            else:row.label(text='',icon='LINKED')
    screen_mode=bool(scope_values(scene,layer,scope).get('Consistent Screen Strokes',True))
    legacy_only={'Padding','Camera Border','Cast Shadow','Intersecting Edges','Sharp Edges','Smooth Iterations','Crease Angle','Wrapping','2D/3D','Fill Holes'}
    used=set()
    for ident,title,labels,closed in GROUPS:
        header,body=layout.panel('custom_paint_'+scope+'_'+ident,default_closed=closed)
        header.label(text=title)
        if body:
            if ident=='stroke' and screen_mode:
                body.label(text='Length 1 = 10% of image height')
                body.label(text='Width 1 = 1% of image height')
                body.label(text='Spill: 0 inward / 0.5 centered / 1 outward')
                body.label(text='Feature Fit adapts thin parts within size limits')
            if ident=='contour':body.label(text='Guide uses the active scene camera')
            for item in sorted(META,key=lambda item:item['label']!='Consistent Screen Strokes'):
                if item['label'] in labels and item['type']!='NodeSocketMenu' and not (screen_mode and item['label'] in legacy_only):draw_item(body,item)
        used.update(labels)
    header,body=layout.panel('custom_paint_'+scope+'_advanced',default_closed=True)
    header.label(text='Additional settings')
    if body:
        for item in META:
            if item['label'] not in used and item['type']!='NodeSocketMenu' and not (screen_mode and item['label'] in legacy_only):draw_item(body,item)
        body.label(text='Brush/menu choices: native Modifier tab')
        if screen_mode:body.label(text='Surface-wrapping controls apply in legacy mode')

class CUSTOMPAINT_PT_Pipeline(bpy.types.Panel):
    bl_label='Custom Paint';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=-10
    def draw(self,context):
        layout=self.layout;s=context.scene
        layout.label(text='Project defaults > Scene > Layer')
        layout.label(text='Profiles provide foreground/background defaults')
        if not s.paint_filter.layers:
            layout.operator('paint_filter.add_layer');return
        layout.label(text='Each section edits its named target')
        layout.prop(s,'custom_paint_update_mode',text='Paint updates')
        if updates.count():
            layout.label(text='%d pending changes'%updates.count(),icon='TIME')
            row=layout.row(align=True);row.operator('custom_paint.apply_pending',icon='FILE_REFRESH');row.operator('custom_paint.discard_pending',text='',icon='X')
        elif s.custom_paint_update_mode=='SETTLED':layout.label(text='Sliders apply once after a short pause')
        elif s.custom_paint_update_mode=='MANUAL':layout.label(text='Adjust settings, then click Update paint')
        if updates.ERROR:layout.label(text=updates.ERROR,icon='ERROR')
        layout.prop(s,'custom_paint_fast_transform')
        layout.label(text='Moves use geometry; paint returns on release')
        roi.draw(layout,context)
        if ERROR:layout.label(text=ERROR,icon='ERROR')

class CUSTOMPAINT_PT_SceneSettings(bpy.types.Panel):
    bl_label='Scene settings';bl_parent_id='CUSTOMPAINT_PT_Pipeline';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=1;bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        s=context.scene;l=self.layout
        l.label(text=s.name,icon='SCENE_DATA')
        l.label(text='Applies to every layer in this scene')
        l.label(text='Explicit layer overrides take priority')
        l.label(text='Linked values may differ by profile')
        draw_scope(l,s,'SCENE','custom_paint_scene')

class CUSTOMPAINT_PT_SelectedLayer(bpy.types.Panel):
    bl_label='Selected layer';bl_parent_id='CUSTOMPAINT_PT_Pipeline';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=2
    def draw(self,context):
        s=context.scene;d=s.paint_filter;l=self.layout
        row=l.row()
        row.template_list('PAINTFILTER_UL_Layers','',d,'layers',d,'active',rows=3)
        buttons=row.column(align=True)
        up=buttons.row();up.enabled=d.active>0
        up.operator('paint_filter.reorder_layer',text='',icon='TRIA_UP').direction='UP'
        down=buttons.row();down.enabled=d.active<len(d.layers)-1
        down.operator('paint_filter.reorder_layer',text='',icon='TRIA_DOWN').direction='DOWN'
        l.label(text='List order; visibility follows scene depth')
        layer=active(s)
        if not layer:return
        l.label(text='Editing: '+layer.name,icon='OUTLINER_OB_GROUP_INSTANCE')
        l.label(text='Only this layer; arrow restores inheritance')
        row=l.row(align=True);row.operator('paint_filter.assign_selected',text='Assign');row.operator('paint_filter.unassign_selected',text='Unassign')
        draw_scope(l,s,'LAYER','custom_paint_layer')
        l.operator('custom_paint.capture',text='Keep native modifier edits')

class CUSTOMPAINT_PT_ProjectDefaults(bpy.types.Panel):
    bl_label='Project defaults - all scenes';bl_parent_id='CUSTOMPAINT_PT_Pipeline';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=0;bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        l=self.layout
        l.label(text='Saved to the shared project settings',icon='WORLD')
        l.label(text='Scene and layer overrides keep their values')
        draw_scope(l,context.scene,'GLOBAL','custom_paint_project')
        l.operator('custom_paint.sync',icon='FILE_REFRESH')

class CUSTOMPAINT_PT_Profile(bpy.types.Panel):
    bl_label='Advanced: shared layer profiles';bl_parent_id='CUSTOMPAINT_PT_Pipeline';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=3;bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        s=context.scene;layer=active(s)
        if not layer:return
        self.layout.label(text='Profile: '+settings.profile(layer))
        self.layout.label(text='Shared by layers using this profile')
        draw_scope(self.layout,s,'PROFILE','custom_paint_profile')

class CUSTOMPAINT_PT_Guide(bpy.types.Panel):
    bl_label='Guide status';bl_parent_id='CUSTOMPAINT_PT_Pipeline';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=4;bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        s=context.scene;l=self.layout
        l.label(text='Camera: '+(s.camera.name if s.camera else 'None'))
        l.label(text=s.get('cfl_contour_status','Guide will build automatically'))
        if s.get('cfl_contour_error'):l.label(text=s['cfl_contour_error'],icon='ERROR')
        l.operator('custom_paint.rebuild_guide',icon='FILE_REFRESH')

@persistent
def before_load(*args):
    updates.flush();updates.stop()

@persistent
def reload_handler(*args):
    global _last_state
    try:updates.flush();settings.load(True);settings.sync_all();refresh(bpy.context.scene);_last_state=None
    except (OSError,ValueError,KeyError) as ex:print('Custom Paint:',ex)

def poll():
    global _last_state,_last_mtime,ERROR
    try:
        mtime=settings.CONFIG.stat().st_mtime_ns
        if mtime!=_last_mtime:
            settings.load(True);settings.sync_all();_last_mtime=mtime;_last_state=None
        scene=bpy.context.scene
        state=(scene.as_pointer(),scene.paint_filter.active,scene.custom_paint.scope,settings._generation)
        if state!=_last_state:refresh(scene);_last_state=state
        ERROR=''
    except (OSError,ValueError,KeyError,AttributeError,ReferenceError) as ex:ERROR=str(ex)
    return 1.0

@persistent
def native_edit_handler(scene,depsgraph):
    if getattr(settings,'_syncing',False) or updates._flushing:return
    if not scene.get('cfl_paint_registry_version'):return
    updated={u.id.original for u in depsgraph.updates if isinstance(u.id,bpy.types.Object)}
    for layer in scene.paint_filter.layers:
        if layer.effect_object in updated:
            changed=settings.capture_layer(scene,layer)
            if changed:refresh(scene)

classes=[CUSTOMPAINT_PG_Editor,CUSTOMPAINT_OT_ApplyPending,CUSTOMPAINT_OT_DiscardPending,CUSTOMPAINT_OT_Inherit,CUSTOMPAINT_OT_Sync,CUSTOMPAINT_OT_Capture,CUSTOMPAINT_OT_RebuildGuide,CUSTOMPAINT_PT_Pipeline,CUSTOMPAINT_PT_ProjectDefaults,CUSTOMPAINT_PT_SceneSettings,CUSTOMPAINT_PT_SelectedLayer,CUSTOMPAINT_PT_Profile,CUSTOMPAINT_PT_Guide]
def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.types.Scene.custom_paint=bpy.props.PointerProperty(type=CUSTOMPAINT_PG_Editor)
    bpy.types.Scene.custom_paint_update_mode=bpy.props.EnumProperty(name='Paint updates',items=[('SETTLED','After pause','Apply once after slider movement pauses; keep full quality'),('LIVE','Live','Rebuild immediately for every value change'),('MANUAL','Manual','Stage several edits, then click Update paint; saving/rendering applies pending values')],default='SETTLED',update=mode_changed)
    for name in EDITORS:setattr(bpy.types.Scene,name,bpy.props.PointerProperty(type=CUSTOMPAINT_PG_Editor))
    for handlers in [bpy.app.handlers.load_post,bpy.app.handlers.render_pre,bpy.app.handlers.save_pre]:handlers.append(reload_handler)
    bpy.app.handlers.load_pre.append(before_load)
    bpy.app.handlers.depsgraph_update_post.append(native_edit_handler)
    bpy.app.timers.register(poll,first_interval=1.0,persistent=True)
def unregister():
    updates.flush();updates.stop()
    if bpy.app.timers.is_registered(poll):bpy.app.timers.unregister(poll)
    if native_edit_handler in bpy.app.handlers.depsgraph_update_post:bpy.app.handlers.depsgraph_update_post.remove(native_edit_handler)
    for handlers in [bpy.app.handlers.load_post,bpy.app.handlers.render_pre,bpy.app.handlers.save_pre]:
        if reload_handler in handlers:handlers.remove(reload_handler)
    if before_load in bpy.app.handlers.load_pre:bpy.app.handlers.load_pre.remove(before_load)
    for name in EDITORS:delattr(bpy.types.Scene,name)
    del bpy.types.Scene.custom_paint
    del bpy.types.Scene.custom_paint_update_mode
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
