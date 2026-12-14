# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    'name': 'Cascadeur Scene Bridge',
    'author': 'Kiha / Codex',
    'version': (0, 2, 0),
    'blender': (4, 4, 0),
    'location': 'View3D > Sidebar > Simple Blender',
    'description': 'Scene-based Cascadeur files and timeline overwrite using Cascadeur Bridge',
    'category': 'Animation',
}

import importlib
from pathlib import Path
import shutil
import time

import bpy

from .storage import excluded, read_metadata, scene_paths


def _bridge():
    if 'cascadeur_bridge' not in bpy.context.preferences.addons:
        raise RuntimeError('Enable Cascadeur Bridge before using the Scene Bridge.')
    return importlib.import_module('cascadeur_bridge')


def install_command():
    _bridge()
    from cascadeur_bridge.utils.csc_handling import CascadeurHandler
    destination = Path(CascadeurHandler().commands_path) / 'externals' / 'cascadeur_scene.py'
    if not (destination.parent / 'bridge_workflow.py').is_file():
        raise RuntimeError('Install the automatic Cascadeur Bridge requirements first.')
    source = Path(__file__).with_name('cascadeur_scene.py')
    if not destination.is_file() or destination.read_bytes() != source.read_bytes():
        if destination.is_file():
            backup = Path(bpy.utils.user_resource('CONFIG')) / 'cascadeur-scene-bridge-backups'
            backup.mkdir(exist_ok=True)
            shutil.copy2(destination, backup / ('cascadeur_scene-' + str(time.time_ns()) + '.py'))
        shutil.copy2(source, destination)


class CSB_OT_transfer(bpy.types.Operator):
    bl_idname = 'cascadeur_scene.transfer'
    bl_label = 'Cascadeur Scene'
    bl_description = 'Export replaces Cascadeur animation; Import overwrites existing Blender timeline actions'
    bl_options = {'REGISTER', 'UNDO'}
    operation: bpy.props.EnumProperty(items=[('export', 'Export', ''), ('import', 'Import', ''), ('open', 'Open', '')])
    all_scenes: bpy.props.BoolProperty(default=False)
    scene_name: bpy.props.StringProperty()

    @classmethod
    def poll(cls, context):
        try:
            from cascadeur_bridge import addon_info
            return addon_info.operation_completed
        except ImportError:
            return False

    def _cleanup(self, context):
        if getattr(self, '_server', None):
            self._server.close()
            self._server = None
        if getattr(self, '_timer', None):
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if getattr(self, '_owns_busy', False):
            from cascadeur_bridge import addon_info
            addon_info.operation_completed = True
            self._owns_busy = False
        for window in context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()

    def execute(self, context):
        try:
            _bridge()
            install_command()
            from cascadeur_bridge import addon_info
            from cascadeur_bridge.utils.server_socket import ServerSocket
            from cascadeur_bridge.utils.csc_handling import CascadeurHandler
            if not addon_info.operation_completed:
                raise RuntimeError('Another Cascadeur transfer is running.')
            CascadeurHandler().start_cascadeur()
            scene = bpy.data.scenes.get(self.scene_name) if self.scene_name else context.scene
            if scene is None or (excluded(scene.name) and not (self.operation == 'export' and self.all_scenes)):
                raise ValueError('Choose a shot scene. Assets and Edit are excluded.')
            self._scene = scene
            if self.operation == 'export':
                from .transfer import characters, prepare_scene
                scenes = [s for s in bpy.data.scenes if not excluded(s.name) and characters(s)] if self.all_scenes else [scene]
                if not scenes:
                    raise ValueError('No scenes with skinned characters found.')
                # Preflight before baking the first scene.
                for candidate in scenes:
                    scene_paths(bpy.data.filepath, candidate.name)
                    characters(candidate)
                self._request = {'operation': 'export', 'scenes': [prepare_scene(s) for s in scenes]}
            else:
                folder, _ = scene_paths(bpy.data.filepath, scene.name)
                metadata = read_metadata(folder)
                if not metadata or metadata.get('pending'):
                    raise ValueError('Export this scene successfully first.')
                self._request = {'operation': self.operation, 'folder': str(folder)}
            self._server = ServerSocket()
            addon_info.operation_completed = False
            self._owns_busy = True
            self._sent = False
            self._deadline = time.monotonic() + 1800
            self._timer = context.window_manager.event_timer_add(.1, window=context.window)
            CascadeurHandler().execute_csc_command('commands.externals.cascadeur_scene')
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self._cleanup(context)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self._cleanup(context)
            self.report({'INFO'}, 'Stopped waiting; Cascadeur may still finish its current export.')
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        try:
            if time.monotonic() > self._deadline:
                raise TimeoutError('Cascadeur transfer timed out. Check its Event log.')
            self._server.run()
            if not self._server.client_socket:
                return {'PASS_THROUGH'}
            if not self._sent:
                self._server.send_message(self._request)
                self._sent = True
            response = self._server.poll_message()
            if response is None:
                return {'PASS_THROUGH'}
            if response.get('status') == 'progress':
                self.report({'INFO'}, response['message'])
                return {'PASS_THROUGH'}
            if response.get('status') != 'success':
                raise RuntimeError(response.get('message', 'Cascadeur transfer failed.'))
            if self.operation == 'import':
                if bpy.data.filepath != response['metadata']['source_blend']:
                    raise ValueError('The Blender file changed while waiting. Import from the source file.')
                from .return_animation import apply_return
                result = apply_return(self._scene, response['metadata'], response['file'])
                self.report({'INFO'}, 'Updated ' + str(result['characters']) + ' characters on their existing timelines')
            elif self.operation == 'export':
                self.report({'INFO'}, 'Exported ' + str(len(response['scenes'])) + ' scenes to Cascadeur')
            self._cleanup(context)
            return {'FINISHED'}
        except Exception as exc:
            self._cleanup(context)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class CSB_PT_panel(bpy.types.Panel):
    bl_label = 'Cascadeur'
    bl_idname = 'CSB_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Simple Blender'

    def draw(self, context):
        layout = self.layout
        if 'cascadeur_bridge' not in context.preferences.addons:
            layout.label(text='Enable Cascadeur Bridge first', icon='ERROR')
            return
        row = layout.row(align=True)
        row.enabled = bool(bpy.data.filepath) and not excluded(context.scene.name)
        row.scale_y = 1.3
        row.operator('cascadeur_scene.transfer', text='Export', icon='EXPORT').operation = 'export'
        row.operator('cascadeur_scene.transfer', text='Import', icon='IMPORT').operation = 'import'
        for scene in bpy.data.scenes:
            if excluded(scene.name):
                continue
            row = layout.row(align=True)
            row.label(text=scene.name, icon='SCENE_DATA')
            button = row.operator('cascadeur_scene.transfer', text='Open', icon='FILE_FOLDER')
            button.operation = 'open'
            button.scene_name = scene.name
        layout.separator()
        button = layout.operator('cascadeur_scene.transfer', text='Export All Scenes', icon='EXPORT')
        button.operation = 'export'
        button.all_scenes = True
        if not bpy.data.filepath:
            layout.label(text='Save the .blend once first', icon='INFO')


classes = (CSB_OT_transfer, CSB_PT_panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
