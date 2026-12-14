"""File-local helpers for Simple Blender; no installed add-on is required.

Run this text once in Blender's Text Editor (Alt-P), or use the supplied launcher.
Only the new authoring file is handled; no source library or live session is saved.
"""
import bpy
import json
from mathutils import Matrix

ASSET_SCENE = '01_ASSETS'
EDIT_SCENE = '00_EDIT'


def copy_rna(source, target, mapping):
    for prop in source.bl_rna.properties:
        name = prop.identifier
        if name in {'rna_type', 'name', 'type'} or prop.is_readonly:
            continue
        try:
            value = getattr(source, name)
            if prop.type == 'POINTER' and isinstance(value, bpy.types.Object):
                value = mapping.get(value, value)
            if getattr(target, name) != value:
                setattr(target, name, value)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            pass


def copy_modifiers(source, target, mapping):
    """Preserve shot GN input choices while syncing the shared construction."""
    names = {m.name for m in source.modifiers}
    for modifier in list(target.modifiers):
        if modifier.name.startswith('Shot.'):
            continue
        if modifier.name not in names:
            target.modifiers.remove(modifier)
    for original in source.modifiers:
        existing = target.modifiers.get(original.name)
        if existing and existing.type != original.type:
            target.modifiers.remove(existing)
            existing = None
        if existing is None:
            existing = target.modifiers.new(original.name, original.type)
        copy_rna(original, existing, mapping)
        if original.type == 'NODES' and original.node_group:
            baseline = json.loads(target.get('sb_gn_defaults', '{}'))
            current_defaults = {}
            for socket in original.node_group.interface.items_tree:
                if socket.item_type != 'SOCKET' or socket.in_out != 'INPUT' or socket.socket_type == 'NodeSocketGeometry':
                    continue
                try:
                    src = getattr(original.properties.inputs, socket.identifier)
                    dst = getattr(existing.properties.inputs, socket.identifier)
                    value = src.value
                    if isinstance(value, bpy.types.Object):
                        value = mapping.get(value, value)
                    encode = lambda v: ('ID:' + v.name_full) if isinstance(v, bpy.types.ID) else list(v) if hasattr(v, '__len__') and not isinstance(v, str) else v
                    key = original.name + '/' + socket.identifier
                    current_defaults[key] = encode(value)
                    if key not in baseline or encode(dst.value) == baseline[key]:
                        dst.value = value
                except (AttributeError, TypeError, ValueError, RuntimeError):
                    pass
            target['sb_gn_defaults'] = json.dumps(current_defaults)
        try:
            keys = list(original.keys())
        except TypeError:
            keys = []
        for key in keys:
            if key != '_RNA_UI':
                try:
                    value = original[key]
                    existing[key] = mapping.get(value, value) if isinstance(value, bpy.types.Object) else value
                except (TypeError, ValueError, RuntimeError):
                    pass


def sync_vertex_groups(original, obj):
    names = [g.name for g in original.vertex_groups]
    if [g.name for g in obj.vertex_groups] == names:
        return
    while len(obj.vertex_groups) < len(names):
        obj.vertex_groups.new(name='SB.Group')
    # Only remove unused trailing slots; weights live on the shared mesh.
    while len(obj.vertex_groups) > len(names):
        index = len(obj.vertex_groups)-1
        if any(g.group == index for v in obj.data.vertices for g in v.groups):
            raise ValueError('Cannot remove a weighted variant-only vertex group: ' + obj.name)
        obj.vertex_groups.remove(obj.vertex_groups[-1])
    for i,g in enumerate(obj.vertex_groups):
        g.name = '__SB_TEMP_GROUP_' + str(i)
    for g,name in zip(obj.vertex_groups,names):
        g.name = name


def _sync_instance(collection):
    asset = collection.get('sb_asset')
    handle = collection.get('sb_handle')
    if not isinstance(asset, bpy.types.Collection) or not handle:
        return
    source_objects = list(asset.all_objects)
    by_id = {o.get('sb_source_id'): o for o in collection.objects if o != handle}
    mapping = {}
    created = set()
    for original in source_objects:
        if not original.get('sb_id'):
            # IDs remain in this new file only, including later accessories.
            import uuid
            original['sb_id'] = uuid.uuid4().hex
        key = original['sb_id']
        obj = by_id.get(key)
        if obj is None:
            obj = original.copy()
            obj.animation_data_clear()
            obj.name = handle.name + '.' + original.name
            obj['sb_source_id'] = key
            collection.objects.link(obj)
            created.add(obj)
        if original.data is not None:
            obj.data = original.data
        obj['sb_asset_object'] = original
        mapping[original] = obj
    for obj in list(collection.objects):
        if obj == handle or not obj.get('sb_source_id'):
            continue
        if obj not in mapping.values():
            # Removing an asset part removes only its instance, never shot extras.
            bpy.data.objects.remove(obj, do_unlink=True)
    for original, obj in mapping.items():
        desired_parent = mapping.get(original.parent, handle)
        if obj.parent != desired_parent or obj in created:
            obj.parent = desired_parent
            obj.matrix_parent_inverse = Matrix.Identity(4)
        # Scene placement/animation belongs on the handle and shot rig.
        # Source part transforms remain asset-owned unless explicitly detached.
        if not obj.get('sb_local_transform', False):
            matrix = original.matrix_basis.copy()
            if original.parent not in mapping:
                # Masters may live in an inactive scene. matrix_world can be
                # stale there; build their authored transform from local data.
                parent = original.parent
                while parent is not None:
                    matrix = parent.matrix_basis @ matrix
                    parent = parent.parent
                matrix = Matrix.Translation(-asset.instance_offset) @ matrix
            obj.matrix_basis = matrix
        if original.type == 'MESH':
            sync_vertex_groups(original, obj)
            for index, slot in enumerate(original.material_slots):
                if index < len(obj.material_slots):
                    obj.material_slots[index].link = slot.link
                    if slot.link == 'OBJECT':
                        obj.material_slots[index].material = slot.material
        copy_modifiers(original, obj, mapping)
        if obj in created:
            for original_constraint, constraint in zip(original.constraints, obj.constraints):
                copy_rna(original_constraint, constraint, mapping)
            if original.type == 'ARMATURE':
                for bone in obj.pose.bones:
                    bone.matrix_basis.identity()
                    for constraint in bone.constraints:
                        if hasattr(constraint, 'target'):
                            constraint.target = mapping.get(constraint.target, constraint.target)
        obj.update_tag()


def sync_base_variants():
    """Refresh named character variants from their editable base asset.

    Mesh weights belong to the shared mesh; group names belong to each object.
    Keep that index/name contract aligned without clearing shared deform data.
    Variant root placement, materials, paint roles and pose Actions stay local.
    """
    for collection in bpy.data.collections:
        base = collection.get('sb_base_asset')
        if not isinstance(base, bpy.types.Collection):
            continue
        source_objects = list(base.all_objects)
        mapping = {o.get('sb_base_object'): o for o in collection.objects if isinstance(o.get('sb_base_object'), bpy.types.Object)}
        created = set()
        for original in source_objects:
            if original in mapping:
                continue
            if not original.get('sb_id'):
                import uuid
                original['sb_id'] = uuid.uuid4().hex
            obj = original.copy()
            obj.animation_data_clear()
            obj.name = collection.name.removeprefix('Asset.') + '.' + original.name
            obj['sb_id'] = collection['sb_asset_id'] + '.base.' + original['sb_id']
            obj['sb_base_object'] = original
            obj['custom_paint_layer'] = collection.get('sb_variant_role', 3)
            collection.objects.link(obj)
            mapping[original] = obj
            created.add(obj)
        for original,obj in list(mapping.items()):
            if original not in source_objects:
                bpy.data.objects.remove(obj, do_unlink=True)
                del mapping[original]
        for original, obj in mapping.items():
            if original.data is not None:
                obj.data = original.data
            if original.parent in mapping:
                obj.parent = mapping[original.parent]
                obj.matrix_parent_inverse = original.matrix_parent_inverse.copy()
                obj.matrix_basis = original.matrix_basis.copy()
            if original.type == 'MESH':
                sync_vertex_groups(original, obj)
                material = collection.get('sb_variant_material')
                if isinstance(material, bpy.types.Material):
                    for slot in obj.material_slots:
                        slot.link = 'OBJECT'
                        slot.material = material
            copy_modifiers(original, obj, mapping)
            if obj in created:
                for src,dst in zip(original.constraints,obj.constraints):
                    copy_rna(src,dst,mapping)


def sync_instances():
    sync_base_variants()
    for collection in list(bpy.data.collections):
        if collection.get('sb_instance'):
            _sync_instance(collection)
    bpy.context.view_layer.update()


def instance_asset(asset, scene, label=None, location=(0, 0, 0)):
    collection = bpy.data.collections.new((label or asset.name) + ' · linked asset')
    parent = next((c for c in scene.collection.children if c.get('sb_shot_assets')), scene.collection)
    parent.children.link(collection)
    handle = bpy.data.objects.new((label or asset.name) + '.Control', None)
    handle.empty_display_type = 'CIRCLE'
    handle.empty_display_size = 0.6
    handle.location = location
    collection.objects.link(handle)
    collection['sb_instance'] = True
    collection['sb_asset'] = asset
    collection['sb_handle'] = handle
    handle['sb_asset'] = asset
    _sync_instance(collection)
    return collection, handle


class SB_OT_Sync(bpy.types.Operator):
    bl_idname = 'simple_blender.sync_assets'
    bl_label = 'Refresh All Asset Instances'
    bl_description = 'Sync new parts, modifiers and shared data; preserve shot poses, actions and control placement'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        sync_instances()
        self.report({'INFO'}, 'Shared assets refreshed; shot poses and actions preserved')
        return {'FINISHED'}


class SB_OT_Scene(bpy.types.Operator):
    bl_idname = 'simple_blender.open_scene'
    bl_label = 'Open Scene'
    scene_name: bpy.props.StringProperty()

    def execute(self, context):
        context.window.scene = bpy.data.scenes[self.scene_name]
        if context.area and context.area.type == 'VIEW_3D' and context.scene.camera:
            context.area.spaces.active.region_3d.view_perspective = 'CAMERA'
        return {'FINISHED'}


def asset_choices(self, context):
    return [(c.name, c.name.removeprefix('Asset.'), '') for c in bpy.data.collections if c.get('sb_asset_master')]


class SB_OT_AddAsset(bpy.types.Operator):
    bl_idname = 'simple_blender.add_asset'
    bl_label = 'Add Shared Asset'
    bl_options = {'REGISTER', 'UNDO'}
    asset_name: bpy.props.EnumProperty(name='Asset', items=asset_choices)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        if not context.scene.get('sb_shot'):
            self.report({'ERROR'}, 'Choose a SH shot scene first')
            return {'CANCELLED'}
        _, handle = instance_asset(bpy.data.collections[self.asset_name], context.scene, location=context.scene.cursor.location)
        for obj in context.selected_objects:
            obj.select_set(False)
        handle.select_set(True)
        context.view_layer.objects.active = handle
        return {'FINISHED'}


def duplicate_shot(source):
    import re
    numbers = [int(m.group(1)) for s in bpy.data.scenes if (m := re.match(r'SH(\d+)', s.name))]
    number = ((max(numbers, default=0) // 10) + 1) * 10
    scene = source.copy()
    scene.name = f'SH{number:03d}_NewShot'
    scene['sb_shot_id'] = f'SH{number:03d}'
    # Scene.copy shares collections. Copy the hierarchy and objects, retaining
    # mesh/material/armature data and copying all Actions for an independent shot.
    mapping = {}
    collections = {}

    def duplicate_collection(original, parent):
        local = original.copy()
        local.name = scene['sb_shot_id'] + '.' + original.name
        for child in list(local.children):
            local.children.unlink(child)
        for obj in list(local.objects):
            local.objects.unlink(obj)
        parent.children.link(local)
        collections[original] = local
        for obj in original.objects:
            if obj not in mapping:
                copy = obj.copy()
                copy.name = scene['sb_shot_id'] + '.' + obj.name
                if obj.type in {'CAMERA', 'LIGHT'}:
                    copy.data = obj.data.copy()
                if copy.animation_data:
                    if copy.animation_data.action:
                        copy.animation_data.action = copy.animation_data.action.copy()
                    for track in copy.animation_data.nla_tracks:
                        for strip in track.strips:
                            if strip.action:
                                strip.action = strip.action.copy()
                mapping[obj] = copy
            local.objects.link(mapping[obj])
        for child in original.children:
            duplicate_collection(child, local)

    for collection in list(scene.collection.children):
        scene.collection.children.unlink(collection)
        duplicate_collection(collection, scene.collection)
    for original, obj in mapping.items():
        obj.parent = mapping.get(original.parent, original.parent)
        for modifier in obj.modifiers:
            if modifier.type == 'ARMATURE':
                modifier.object = mapping.get(modifier.object, modifier.object)
        for constraint in obj.constraints:
            if hasattr(constraint, 'target'):
                constraint.target = mapping.get(constraint.target, constraint.target)
        if obj.type == 'ARMATURE':
            for bone in obj.pose.bones:
                for constraint in bone.constraints:
                    if hasattr(constraint, 'target'):
                        constraint.target = mapping.get(constraint.target, constraint.target)
    for original, local in collections.items():
        if original.get('sb_handle'):
            local['sb_handle'] = mapping[original['sb_handle']]
    scene.camera = mapping.get(source.camera)
    master = bpy.data.scenes[EDIT_SCENE]
    editor = master.sequence_editor_create()
    start = max((s.frame_final_end for s in editor.strips), default=1)
    strip = editor.strips.new_scene(scene.name, scene, 2, int(start))
    strip.scene_input = 'CAMERA'
    master.frame_end = int(strip.frame_final_end) - 1
    return scene


class SB_OT_NewShot(bpy.types.Operator):
    bl_idname = 'simple_blender.new_shot'
    bl_label = 'Duplicate as Independent Shot'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if not context.scene.get('sb_shot'):
            self.report({'ERROR'}, 'Choose a SH shot scene first')
            return {'CANCELLED'}
        context.window.scene = duplicate_shot(context.scene)
        return {'FINISHED'}


def draw_panel(layout, context):
    layout.label(text='Scene layout & animation only', icon='SCENE_DATA')
    row = layout.row(align=True)
    row.operator('simple_blender.open_scene', text='Assets').scene_name = ASSET_SCENE
    row.operator('simple_blender.open_scene', text='Master Edit').scene_name = EDIT_SCENE
    for scene in bpy.data.scenes:
        if scene.get('sb_shot'):
            layout.operator('simple_blender.open_scene', text=scene.name, icon='CAMERA_DATA').scene_name = scene.name
    layout.separator()
    layout.operator('simple_blender.add_asset', icon='OUTLINER_COLLECTION')
    layout.operator('simple_blender.new_shot', icon='DUPLICATE')
    layout.operator('simple_blender.sync_assets', icon='FILE_REFRESH')
    layout.label(text='Edit shared geometry in 01_ASSETS.')
    layout.label(text='Pose and keyframe rigs in each shot.')


class SB_PT_Assets(bpy.types.Panel):
    bl_label = 'Simple Blender'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Simple Blender'

    def draw(self, context):
        draw_panel(self.layout, context)


class SB_PT_Edit(bpy.types.Panel):
    bl_label = 'Simple Blender'
    bl_space_type = 'SEQUENCE_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'Simple Blender'

    def draw(self, context):
        draw_panel(self.layout, context)


CLASSES = (SB_OT_Sync, SB_OT_Scene, SB_OT_AddAsset, SB_OT_NewShot, SB_PT_Assets, SB_PT_Edit)
_last_workspace = None
_last_shot = 'SH010_Opening'


def workspace_scene():
    """Bind the file's Assets/Edit workspaces without changing other sessions."""
    global _last_workspace, _last_shot
    window = bpy.context.window
    if not window or EDIT_SCENE not in bpy.data.scenes or ASSET_SCENE not in bpy.data.scenes:
        return 0.3
    if window.scene.get('sb_shot'):
        _last_shot = window.scene.name
    name = window.workspace.name
    if name != _last_workspace:
        _last_workspace = name
        destination = {'Assets': ASSET_SCENE, 'Edit': EDIT_SCENE, 'Animate': _last_shot}.get(name)
        if destination and destination in bpy.data.scenes:
            window.scene = bpy.data.scenes[destination]
        for area in window.screen.areas:
            if area.type == 'VIEW_3D' and window.scene.camera:
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
            elif area.type == 'SEQUENCE_EDITOR':
                area.spaces.active.view_type = 'SEQUENCER_PREVIEW'
    return 0.3


def register():
    for cls in CLASSES:
        if issubclass(cls,bpy.types.Operator):
            namespace,name=cls.bl_idname.split('.')
            existing=bpy.types.Operator.bl_rna_get_subclass_py(namespace.upper()+'_OT_'+name)
        else:
            existing = getattr(bpy.types, cls.__name__, None)
        if existing:
            bpy.utils.unregister_class(existing)
        bpy.utils.register_class(cls)
    if not bpy.app.background:
        for timer in list(getattr(bpy, '_simple_blender_timers', [])):
            if bpy.app.timers.is_registered(timer):
                bpy.app.timers.unregister(timer)
        bpy._simple_blender_timers = [workspace_scene]
        bpy.app.timers.register(workspace_scene, first_interval=0.2)


if __name__ == '__main__':
    register()
