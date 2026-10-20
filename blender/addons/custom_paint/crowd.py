"""Reusable crowd controls and the procedural-to-editable animation handoff.

Run inside Blender: sys.path.insert(0, PROJECT/'tools'); import crowd
"""
import bpy,math,json
from pathlib import Path
from mathutils import Matrix,Euler

PROJECT=Path(r'G:\My Drive\Projects\000032-cfl-grant-1-red\Main\Custom Paint')
MAX_POPULATION=128
LIMITS={'Population':(0,128),'Seed':(0,1048576),'Area Width':(6.,40.),'Area Depth':(6.,30.),'Scatter Jitter':(0.,.4),'Character Scale':(.5,2.),'Scale Variation':(0.,.2),'Facing Angle':(-math.tau,math.tau),'Facing Variation':(0.,math.pi),'Motion Distance':(0.,3.),'Motion Rate':(0.,3.)}

def controller(scene):
    return next(o for o in scene.objects if o.get('cfl_asset_role')=='crowd_scatter')

def modifier(scene):return controller(scene).modifiers['Crowd Controls']

def sockets(mod):return {i.name:i for i in mod.node_group.interface.items_tree if getattr(i,'in_out',None)=='INPUT'}

def values(scene):
    mod=modifier(scene)
    return {label:getattr(mod.properties.inputs,sock.identifier).value for label,sock in sockets(mod).items()}

def configure(scene,**parameters):
    mod=modifier(scene);interface=sockets(mod)
    for label,value in parameters.items():
        if label not in interface:raise KeyError(label)
        if label in {'Agent State','Points Only'}:raise ValueError('Managed internal control: '+label)
        if label=='Character Source':
            if not isinstance(value,bpy.types.Collection):raise ValueError('Character Source must be a Blender collection')
        elif label in {'Enable Motion','Use Material Override'}:
            if not isinstance(value,bool):raise ValueError(label+' must be boolean')
        elif label=='Character Material':
            if not isinstance(value,bpy.types.Material):raise ValueError('Character Material must be a Blender material')
        elif label in LIMITS:
            low,high=LIMITS[label]
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not low<=value<=high:raise ValueError(f'{label} must be between {low} and {high}')
            if label in {'Population','Seed'} and not isinstance(value,int):raise ValueError(label+' must be an integer')
        else:raise KeyError(label)
    for label,value in parameters.items():getattr(mod.properties.inputs,interface[label].identifier).value=value
    controller(scene).update_tag();mod.node_group.update_tag()

def agent_transforms(scene):
    """Inspect seed-point attributes without changing the visible controller."""
    original=modifier(scene)
    mesh=bpy.data.meshes.new('Crowd.TransformProbe');probe=bpy.data.objects.new('Crowd.TransformProbe',mesh);scene.collection.objects.link(probe);probe.hide_render=True
    try:
        mod=probe.modifiers.new('Probe','NODES');mod.node_group=original.node_group
        for label,sock in sockets(original).items():
            value=getattr(original.properties.inputs,sock.identifier).value
            if value is not None:
                if not isinstance(value,(bpy.types.ID,bool,int,float,str)):value=list(value)
                getattr(mod.properties.inputs,sock.identifier).value=value
        getattr(mod.properties.inputs,sockets(mod)['Points Only'].identifier).value=True
        bpy.context.view_layer.update();evaluated=probe.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        def read(name,index):
            data=evaluated.attributes[name].data[index]
            return list(data.vector) if hasattr(data,'vector') else data.value
        return {int(read('cfl_agent_id',i)):{'position':read('cfl_agent_origin',i),'rotation':read('cfl_agent_rotation',i),'scale':read('cfl_agent_scale',i),'animation_phase':read('cfl_animation_phase',i),'playback_rate':read('cfl_playback_rate',i)} for i in range(len(evaluated.vertices))}
    finally:
        bpy.data.objects.remove(probe,do_unlink=True);bpy.data.meshes.remove(mesh)

def keyframe_parameter(scene,label,frame,value=None):
    """Animate a real Geometry Nodes input; sidebar controls are only adapters."""
    if label not in LIMITS and label not in {'Enable Motion','Use Material Override'}:raise ValueError('This control cannot be keyframed')
    if isinstance(frame,bool) or not isinstance(frame,int):raise ValueError('Frame must be an integer')
    if value is not None:configure(scene,**{label:value})
    mod=modifier(scene);identifier=sockets(mod)[label].identifier
    if not getattr(mod.properties.inputs,identifier).keyframe_insert(data_path='value',frame=frame):raise RuntimeError('Could not insert crowd keyframe')
    return mod.id_data.animation_data.action

def make_editable(scene,agent_id):
    """Give one crowd ID its own linked rig hierarchy and local Action.

    Its procedural copy is excluded. Placement is captured at the current frame;
    this actor can then be posed/keyframed independently of the scatter controls.
    """
    if isinstance(agent_id,bool) or not isinstance(agent_id,int) or not 0<=agent_id<MAX_POPULATION:raise ValueError('Invalid agent ID')
    existing=next((o for o in scene.objects if o.get('cfl_crowd_editable_agent')==agent_id),None)
    if existing:return existing
    records=agent_transforms(scene)
    if agent_id not in records:raise ValueError('Agent is not in the active procedural population')
    source=values(scene)['Character Source']
    if not source.library:raise ValueError('Editable actors require a linked character collection')
    if not any(o.type=='ARMATURE' for o in source.all_objects):raise ValueError('Character Source must contain a rig for editable actors')
    parents=bpy.data.collections.get('Crowd.EditableActors')
    if parents is None:
        parents=bpy.data.collections.new('Crowd.EditableActors');bpy.data.collections['CROWD'].children.link(parents)
    was_linked=source in list(scene.collection.children)
    if not was_linked:scene.collection.children.link(source)
    try:local=source.override_hierarchy_create(scene,bpy.context.view_layer,do_fully_editable=True)
    finally:
        if not was_linked and source in list(scene.collection.children):scene.collection.children.unlink(source)
    if local in list(scene.collection.children):scene.collection.children.unlink(local)
    parents.children.link(local);local.name=f'Crowd.Agent.{agent_id:03d}'
    root=next(o for o in local.all_objects if o.type=='EMPTY' and o.parent is None)
    rig=next(o for o in local.all_objects if o.type=='ARMATURE')
    record=records[agent_id]
    handle=bpy.data.objects.new(f'Crowd.Agent.{agent_id:03d}.Control',None);parents.objects.link(handle)
    handle.matrix_world=controller(scene).matrix_world@Matrix.Translation(record['position'])@Euler(record['rotation']).to_matrix().to_4x4()@Matrix.Diagonal((record['scale'],)*3+(1.,))
    root.parent=handle;root.matrix_parent_inverse=Matrix.Identity(4);root.matrix_basis=Matrix.Identity(4)
    root.name=f'Crowd.Agent.{agent_id:03d}.Root';rig.name=f'Crowd.Agent.{agent_id:03d}.Rig'
    handle['cfl_crowd_editable_agent']=agent_id;handle['cfl_animation_phase']=record['animation_phase'];handle['cfl_playback_rate']=record['playback_rate'];handle['cfl_actor_collection']=local;handle['cfl_actor_root']=root;handle['cfl_actor_rig']=rig
    if rig.animation_data and rig.animation_data.action:
        action=rig.animation_data.action.copy();action.name=f'Crowd.Agent.{agent_id:03d}.Action';rig.animation_data.action=action
        if len(action.slots):rig.animation_data.action_slot=action.slots[0]
    for obj in local.all_objects:
        if obj.type=='MESH':
            appearance=values(scene)
            if appearance['Use Material Override'] and appearance['Character Material']:
                for slot in obj.material_slots:slot.link='OBJECT';slot.material=appearance['Character Material']
            bpy.data.collections['Crowd_PaintSource'].objects.link(obj)
    state=values(scene)['Agent State'];state.data.attributes['cfl_agent_enabled'].data[agent_id].value=False;state.data.update();state.update_tag(refresh={'DATA'});modifier(scene).node_group.update_tag()
    bpy.context.view_layer.update()
    return handle

def resync(scene):
    """Refresh source membership after compatible model hierarchy updates."""
    source=bpy.data.collections['Crowd_PaintSource'];host=controller(scene)
    if host not in list(source.objects):source.objects.link(host)
    actors=bpy.data.collections.get('Crowd.EditableActors')
    if actors:
        for obj in actors.all_objects:
            if obj.type=='MESH' and obj not in list(source.objects):source.objects.link(obj)
    return source
def _get_control(label,default):
    def get(self):
        try:return values(self.id_data)[label]
        except (StopIteration,KeyError):return default
    return get

def _set_control(label):
    def set(self,value):configure(self.id_data,**{label:value})
    return set

class CUSTOMPAINT_PG_Crowd(bpy.types.PropertyGroup):
    """Direct UI adapter to the actual GN inputs, with no second settings cache."""
    population:bpy.props.IntProperty(name='Population',min=0,max=128,get=_get_control('Population',36),set=_set_control('Population'),options=set())
    seed:bpy.props.IntProperty(name='Seed',min=0,max=1048576,get=_get_control('Seed',29),set=_set_control('Seed'),options=set())
    width:bpy.props.FloatProperty(name='Area Width',min=6,max=40,unit='LENGTH',get=_get_control('Area Width',16.),set=_set_control('Area Width'),options=set())
    depth:bpy.props.FloatProperty(name='Area Depth',min=6,max=30,unit='LENGTH',get=_get_control('Area Depth',11.),set=_set_control('Area Depth'),options=set())
    jitter:bpy.props.FloatProperty(name='Scatter Jitter',min=0,max=.4,get=_get_control('Scatter Jitter',.3),set=_set_control('Scatter Jitter'),options=set())
    scale:bpy.props.FloatProperty(name='Character Scale',min=.5,max=2,get=_get_control('Character Scale',1.),set=_set_control('Character Scale'),options=set())
    scale_variation:bpy.props.FloatProperty(name='Scale Variation',min=0,max=.2,get=_get_control('Scale Variation',.07),set=_set_control('Scale Variation'),options=set())
    facing:bpy.props.FloatProperty(name='Facing Angle',min=-math.tau,max=math.tau,subtype='ANGLE',get=_get_control('Facing Angle',0.),set=_set_control('Facing Angle'),options=set())
    facing_variation:bpy.props.FloatProperty(name='Facing Variation',min=0,max=math.pi,subtype='ANGLE',get=_get_control('Facing Variation',1.1),set=_set_control('Facing Variation'),options=set())
    motion:bpy.props.BoolProperty(name='Enable Root Motion',get=_get_control('Enable Motion',False),set=_set_control('Enable Motion'),options=set())
    distance:bpy.props.FloatProperty(name='Motion Distance',min=0,max=3,unit='LENGTH',get=_get_control('Motion Distance',.5),set=_set_control('Motion Distance'),options=set())
    rate:bpy.props.FloatProperty(name='Motion Rate',min=0,max=3,get=_get_control('Motion Rate',.2),set=_set_control('Motion Rate'),options=set())

class CUSTOMPAINT_OT_SelectCrowd(bpy.types.Operator):
    bl_idname='custom_paint.select_crowd';bl_label='Select Crowd Controls'
    def execute(self,context):
        obj=controller(context.scene)
        for selected in context.view_layer.objects:
            if selected.select_get():selected.select_set(False)
        obj.select_set(True);context.view_layer.objects.active=obj
        for area in (context.screen.areas if context.screen else []):
            if area.type=='PROPERTIES':area.spaces.active.context='MODIFIER'
        return {'FINISHED'}

class CUSTOMPAINT_OT_EditableAgent(bpy.types.Operator):
    bl_idname='custom_paint.make_crowd_agent_editable';bl_label='Make Agent Editable';bl_options={'REGISTER','UNDO'}
    agent_id:bpy.props.IntProperty(name='Agent ID',default=0,min=0,max=127,description='Stable ID to convert into its own rig and local Action')
    def invoke(self,context,event):return context.window_manager.invoke_props_dialog(self)
    def execute(self,context):
        from . import interaction
        interaction.pause(context.scene)
        try:
            handle=make_editable(context.scene,self.agent_id)
            for selected in context.view_layer.objects:
                if selected.select_get():selected.select_set(False)
            rig=handle['cfl_actor_rig'];rig.select_set(True);context.view_layer.objects.active=rig
            self.report({'INFO'},f'Agent {self.agent_id} now has an editable rig and local Action')
            return {'FINISHED'}
        except ValueError as ex:
            self.report({'ERROR'},str(ex));return {'CANCELLED'}
        finally:interaction.resume()

class CUSTOMPAINT_PT_Crowd(bpy.types.Panel):
    bl_label='Crowd';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Custom Paint';bl_order=-20
    @classmethod
    def poll(cls,context):return any(o.get('cfl_asset_role')=='crowd_scatter' for o in context.scene.objects)
    def draw(self,context):
        layout=self.layout;editor=context.scene.custom_paint_crowd
        layout.prop(editor,'population');layout.prop(editor,'seed')
        row=layout.row(align=True);row.prop(editor,'width');row.prop(editor,'depth')
        layout.prop(editor,'jitter')
        row=layout.row(align=True);row.prop(editor,'scale');row.prop(editor,'scale_variation')
        layout.prop(editor,'facing');layout.prop(editor,'facing_variation')
        header,body=layout.panel('custom_paint_crowd_motion',default_closed=True);header.label(text='Root motion')
        if body:
            body.prop(editor,'motion');body.prop(editor,'distance');body.prop(editor,'rate')
            body.label(text='Procedural drift; skeletal clips are separate')
        layout.separator()
        layout.operator('custom_paint.make_crowd_agent_editable',icon='ARMATURE_DATA')
        layout.label(text='Creates an individual rig and local Action')
        layout.operator('custom_paint.select_crowd',icon='MOD_PARTICLES')
        layout.label(text='Source/material and keyframes: modifier')

_classes=[CUSTOMPAINT_PG_Crowd,CUSTOMPAINT_OT_SelectCrowd,CUSTOMPAINT_OT_EditableAgent,CUSTOMPAINT_PT_Crowd]
def register():
    for cls in _classes:bpy.utils.register_class(cls)
    bpy.types.Scene.custom_paint_crowd=bpy.props.PointerProperty(type=CUSTOMPAINT_PG_Crowd)
def unregister():
    del bpy.types.Scene.custom_paint_crowd
    for cls in reversed(_classes):bpy.utils.unregister_class(cls)
