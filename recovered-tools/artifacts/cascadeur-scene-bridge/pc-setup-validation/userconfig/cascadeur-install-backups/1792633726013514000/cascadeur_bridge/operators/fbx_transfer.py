import bpy

from .addon_properties import get_csc_export_settings
from ..utils import file_handling
from ..utils.server_socket import ServerSocket
from ..utils.csc_handling import CascadeurHandler
from .. import addon_info

import os
import time


def import_fbx(file_path: str, anim_offset=None, ignore_leaf_bones=None) -> list:
    """
    Importing the provided file with the fbx import settings set on the N panel.

    :param str file_path: FBX file path to be imported
    :return list: List of selected objects in the scene
    """
    addon_props = bpy.context.scene.cbb_fbx_settings
    bpy.ops.import_scene.fbx(
        filepath=file_path,
        # Transform
        global_scale=addon_props.cbb_import_global_scale,
        bake_space_transform=addon_props.cbb_import_apply_transform,
        use_manual_orientation=addon_props.cbb_import_manual_orientation,
        axis_forward=addon_props.cbb_import_axis_forward,
        axis_up=addon_props.cbb_import_axis_up,
        # Animation
        use_anim=addon_props.cbb_import_use_anim,
        anim_offset=addon_props.cbb_import_anim_offset if anim_offset is None else anim_offset,
        # Armature
        ignore_leaf_bones=addon_props.cbb_import_ignore_leaf_bones if ignore_leaf_bones is None else ignore_leaf_bones,
        force_connect_children=addon_props.cbb_import_force_connect_children,
        automatic_bone_orientation=addon_props.cbb_import_automatic_bone_orientation,
        primary_bone_axis=addon_props.cbb_import_primary_bone_axis,
        secondary_bone_axis=addon_props.cbb_import_secondary_bone_axis,
        use_prepost_rot=addon_props.cbb_import_use_prepost_rot,
    )
    # Return the list of imported objects
    return bpy.context.selected_objects


def export_fbx(file_path: str, automatic=False, bake_animation=None) -> None:
    """
    Exporting fbx from Blender to the provided path using the settings
    set on the N panel.

    :param str file_path: Path of the fbx file.
    """
    addon_props = bpy.context.scene.cbb_fbx_settings
    bpy.ops.export_scene.fbx(
        filepath=file_path,
        # Include
        use_selection=True if automatic else addon_props.cbb_export_use_selection,
        object_types={'ARMATURE', 'MESH'} if automatic else addon_props.cbb_export_object_types,
        # Transform
        global_scale=addon_props.cbb_export_global_scale,
        axis_forward=addon_props.cbb_export_axis_forward,
        axis_up=addon_props.cbb_export_axis_up,
        bake_space_transform=addon_props.cbb_export_apply_transform,
        # Armature
        primary_bone_axis=addon_props.cbb_export_primary_bone_axis,
        secondary_bone_axis=addon_props.cbb_export_secondary_bone_axis,
        use_armature_deform_only=addon_props.cbb_export_deform_only,
        add_leaf_bones=addon_props.cbb_export_leaf_bones,
        # Animation
        bake_anim=(True if automatic else addon_props.cbb_export_bake_anim) if bake_animation is None else bake_animation,
        bake_anim_use_nla_strips=False if automatic else addon_props.cbb_export_use_nla_strips,
        bake_anim_use_all_actions=False if automatic else addon_props.cbb_export_use_all_actions,
    )


def get_actions_from_armatures(selected_objects: list) -> list:
    """
    Get the actions from all of the selected objects in Blender.

    :param list selected_objects: List of selected objects
    :return list: List of obj.animation_data.action objects
    """
    actions = []
    for obj in selected_objects:
        if hasattr(obj.animation_data, "action"):
            action = obj.animation_data.action
            if obj.type == "ARMATURE":
                actions.append(action)
            # Keep any shared object actions; Blender removes unused data later.
    return actions


def delete_objects(objects: list) -> None:
    """
    Delete the provided list of objects.

    :param list objects: List of objects
    """
    # Create a copy of the objects list
    objects_copy = objects.copy()

    for obj in objects_copy:
        # Check if the object exists in Blender's data before attempting to remove it
        obj_in_data = bpy.data.objects.get(obj.name)
        if obj_in_data:
            bpy.data.objects.remove(obj, do_unlink=True)
            # Remove the object from the original list to avoid reprocessing
            objects.remove(obj)

    # Update the scene to reflect the changes
    bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)


def apply_action(
    armature: bpy.types.Armature,
    action: bpy.types.Action,
    action_name: str = "cascadeur_action",
) -> None:
    """
    Apply the provided action to the armature with the given name.

    :param bpy.types.Armature armature: Armature object
    :param bpy.types.Action action: Action object to be set
    :param str action_name: New name of the action, defaults to "cascadeur_action"
    """
    # TODO verify the type of armature and action
    # print(f'Type of armature: {type(armature)}')
    # print(f'Type of action: {type(action)}')
    if armature.animation_data and armature.animation_data.action:
        armature.animation_data.action.use_fake_user = True
    action.name = action_name
    if not hasattr(armature.animation_data, "action"):
        armature.animation_data_create()
    armature.animation_data.action = action
    if hasattr(action, 'slots') and len(action.slots):
        armature.animation_data.action_slot = action.slots[0]


class OperatorBaseClass(bpy.types.Operator):
    server_socket = None
    file_path = None
    _timer = None

    def cleanup(self, context):
        if self.server_socket:
            self.server_socket.close()
            self.server_socket = None
        if self._timer:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        addon_info.operation_completed = True
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()

    def start_operator(self, context):
        if not addon_info.operation_completed:
            self.report({'ERROR'}, 'Another bridge operation is already running. Escape cancels it.')
            return False
        try:
            self.server_socket = ServerSocket()
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return False
        addon_info.operation_completed = False
        self._sent = False
        self._deadline = time.monotonic() + 600
        self._timer = context.window_manager.event_timer_add(.1, window=context.window)
        return True

    def modal(self, context, event):
        if event.type == 'ESC':
            self.cleanup(context)
            self.report({'INFO'}, 'Bridge wait cancelled; Cascadeur may finish its current operation.')
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        try:
            if time.monotonic() > self._deadline:
                raise TimeoutError('Cascadeur did not finish within ten minutes. See its event log.')
            self.server_socket.run()
            if not self.server_socket.client_socket:
                return {'PASS_THROUGH'}
            if not self._sent:
                self.server_socket.send_message(self._message)
                self._sent = True
            response = self.server_socket.poll_message()
            if response is None:
                return {'PASS_THROUGH'}
            if isinstance(response, dict) and response.get('status') == 'progress':
                self.report({'INFO'}, response.get('message', 'Preparing character…'))
                return {'PASS_THROUGH'}
            if isinstance(response, dict) and response.get('status') == 'error':
                raise RuntimeError(response.get('message', 'Cascadeur transfer failed'))
            self.complete(context, response)
            self.cleanup(context)
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            self.cleanup(context)
            return {'CANCELLED'}

    def launch(self, context, command):
        try:
            CascadeurHandler().execute_csc_command(command)
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            self.cleanup(context)
            return {'CANCELLED'}


class CBB_OT_export_blender_fbx(OperatorBaseClass):
    """Send the selected character; automatically create or update its Cascadeur posing rig"""
    bl_idname = 'cbb.export_blender_fbx'
    bl_label = 'Send / Update Character'

    def execute(self, context):
        if not self.start_operator(context):
            return {'CANCELLED'}
        self.file_path = file_handling.get_export_path()
        try:
            method = context.scene.cbb_fbx_settings.cbb_import_methods
            if method == 'bridge_auto':
                from ..utils.automatic import prepare
                self._message = prepare(context, self.file_path, export_fbx)
            else:
                export_fbx(self.file_path)
                self._message = {'file_path': self.file_path, 'import_method': method}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            self.cleanup(context)
            return {'CANCELLED'}
        return self.launch(context, 'commands.externals.temp_importer')

    def complete(self, context, response):
        if response != 'SUCCESS' and not (isinstance(response, dict) and response.get('status') == 'success'):
            raise RuntimeError(f'Unexpected Cascadeur response: {response}')
        for key in ('file_path', 'rest_path'):
            path = self._message.get(key)
            if path:
                file_handling.delete_file(path)
        self.report({'INFO'}, response.get('message', 'Character ready') if isinstance(response, dict) else 'Finished')


class CBB_OT_import_cascadeur_fbx(OperatorBaseClass):
    """Import the active Cascadeur scene as new objects"""
    bl_idname = 'cbb.import_cascadeur_fbx'
    bl_label = 'Import Cascadeur Scene'
    batch_export: bpy.props.BoolProperty(name='Import all scenes', default=False)

    def execute(self, context):
        if not self.start_operator(context):
            return {'CANCELLED'}
        self._message = get_csc_export_settings()
        command = 'temp_batch_exporter' if self.batch_export else 'temp_exporter'
        return self.launch(context, f'commands.externals.{command}')

    def complete(self, context, response):
        offset = response.get('frame_start') if isinstance(response, dict) else None
        files = response.get('files') if isinstance(response, dict) else response
        if not isinstance(files, list) or not files:
            raise RuntimeError(f'No FBX returned from Cascadeur: {response}')
        for file in files:
            import_fbx(file, anim_offset=offset)
            file_handling.delete_file(file)
        self.report({'INFO'}, 'Finished')


class CBB_OT_import_action_to_selected(OperatorBaseClass):
    """Apply Cascadeur animation to the selected matching armature; keep its previous action"""
    bl_idname = 'cbb.import_cascadeur_action'
    bl_label = 'Import Cascadeur Action'
    batch_export: bpy.props.BoolProperty(name='Import all scenes', default=False)

    @classmethod
    def poll(cls, context):
        return bool(context.active_object and context.active_object.type == 'ARMATURE')

    def execute(self, context):
        if not self.start_operator(context):
            return {'CANCELLED'}
        self.ao = context.active_object
        self._message = get_csc_export_settings()
        command = 'temp_batch_exporter' if self.batch_export else 'temp_exporter'
        return self.launch(context, f'commands.externals.{command}')

    def complete(self, context, response):
        offset = response.get('frame_start') if isinstance(response, dict) else None
        files = response.get('files') if isinstance(response, dict) else response
        if not isinstance(files, list) or not files:
            raise RuntimeError(f'No animation returned from Cascadeur: {response}')
        if context.scene.cbb_fbx_settings.cbb_import_methods == 'bridge_auto' and not (
                isinstance(response, dict) and response.get('baseline_file')):
            raise RuntimeError('Send this Blender character once to initialize a safe automatic return.')
        if isinstance(response, dict) and response.get('baseline_file'):
            from ..utils.animation_delta import apply_edits
            from ..utils.automatic import character_key
            if response.get('source_key') and character_key(self.ao) != response['source_key']:
                raise RuntimeError('Select the Blender source character for ' + response.get('character_name', 'this Cascadeur scene'))
            if len(files) != 1:
                raise RuntimeError('Return one character at a time.')
            details = apply_edits(self.ao, files[0], response['baseline_file'],
                                  response['frame_start'], response['frame_end'], import_fbx)
            file_handling.delete_file(files[0])
            self.report({'INFO'}, 'Cascadeur edits applied; Blender source and prior action preserved')
            return
        for file in files:
            before = set(bpy.data.objects)
            try:
                objects = list(import_fbx(file, anim_offset=offset))
                rigs = [o for o in objects if o.type == 'ARMATURE' and o.animation_data and o.animation_data.action]
                if len(rigs) != 1:
                    raise RuntimeError('Return one character at a time; the exported file must contain one animated armature.')
                target_names = set(self.ao.data.bones.keys())
                imported_names = set(rigs[0].data.bones.keys())
                # Terminal FBX leaf bones can be omitted; all animated bone paths must still match.
                action = rigs[0].animation_data.action
                if not imported_names.issubset(target_names):
                    raise RuntimeError('The returned skeleton does not match the selected Blender armature.')
                apply_action(self.ao, action, os.path.splitext(os.path.basename(file))[0] + ' · Cascadeur')
            finally:
                for obj in set(bpy.data.objects) - before:
                    bpy.data.objects.remove(obj, do_unlink=True)
            file_handling.delete_file(file)
        self.ao.select_set(True)
        context.view_layer.objects.active = self.ao
        self.report({'INFO'}, 'Cascadeur action applied; previous Blender action preserved')
