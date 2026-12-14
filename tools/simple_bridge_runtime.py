"""File-local Push to three.js controls; no source file is saved by export."""
import bpy
import importlib.util
import json
import subprocess
import sys
import time
import uuid
import os
import webbrowser
from pathlib import Path

_job = None


def configuration():
    if not bpy.data.filepath:
        raise ValueError('Save this authoring project once before pushing.')
    path = Path(bpy.data.filepath).parent / 'bridge-config.json'
    if not path.exists():
        raise ValueError('bridge-config.json is missing. Open the configured Simple Blender file.')
    return json.loads(path.read_text())


def start_push(mode='ALL'):
    global _job
    if _job and _job['process'].poll() is None:
        raise ValueError('A Blender push is already running.')
    config = configuration()
    repo = Path(config['repo'])
    job_dir = repo / 'local' / 'simple-bridge' / 'pushes' / (time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8])
    job_dir.mkdir(parents=True)
    snapshot = job_dir / 'snapshot.blend'
    # This includes unsaved artist edits and every scene dependency without
    # changing bpy.data.filepath or saving over the currently open authoring file.
    bpy.data.libraries.write(str(snapshot), set(bpy.data.scenes), path_remap='ABSOLUTE', compress=True)
    log = (job_dir / 'export.log').open('w')
    command = [bpy.app.binary_path, '--background', '--factory-startup', '--python-exit-code', '1', '--python', str(repo / 'tools' / 'export_simple_bridge.py'), '--', '--source', str(snapshot), '--output', str(Path(config['output'])), '--mode', mode]
    process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
    _job = {'process': process, 'log': log, 'path': job_dir, 'started': time.monotonic(), 'mode': mode}
    bpy.context.window_manager['sb_bridge_status'] = 'Pushing to three.js…'
    return _job


def poll_push():
    global _job
    if not _job:
        return 0.5
    code = _job['process'].poll()
    if code is None:
        bpy.context.window_manager['sb_bridge_status'] = 'Pushing… ' + str(round(time.monotonic()-_job['started'])) + 's'
    else:
        _job['log'].close()
        message = 'Pushed to three.js · browser updated'
        if code != 0:
            lines=(_job['path']/'export.log').read_text(errors='replace').splitlines()
            reason=next((line for line in reversed(lines) if line.startswith(('ValueError:', 'RuntimeError:', 'FileNotFoundError:', 'TypeError:'))), 'See the export log')
            message='Push failed: '+reason.split(': ',1)[-1]
        bpy.context.window_manager['sb_bridge_status'] = message
        print(message, str(_job['path']), flush=True)
        _job = None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'SEQUENCE_EDITOR'}:
                area.tag_redraw()
    return 0.5


class SB_OT_Push(bpy.types.Operator):
    bl_idname = 'simple_blender.push_to_three'
    bl_label = 'Push to three.js'
    bl_description = 'Export a snapshot of all current scenes, including unsaved edits, without saving over this file'
    mode: bpy.props.EnumProperty(items=[('ALL','All Changed Shots',''),('EDIT','Edit Only','')], default='ALL')

    def execute(self, context):
        try:
            start_push(self.mode)
            self.report({'INFO'}, 'Export started; browser will refresh when the complete project is ready')
            return {'FINISHED'}
        except Exception as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}


class SB_OT_Browser(bpy.types.Operator):
    bl_idname = 'simple_blender.open_three'
    bl_label = 'Open three.js Preview'

    def execute(self, context):
        try:
            webbrowser.open(configuration()['url'])
            return {'FINISHED'}
        except Exception as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}


def draw(layout, context):
    layout.operator('simple_blender.push_to_three', icon='EXPORT').mode = 'ALL'
    layout.operator('simple_blender.push_to_three', text='Push Edit Only', icon='SEQUENCE').mode = 'EDIT'
    layout.operator('simple_blender.open_three', icon='WORLD')
    import textwrap
    for line in textwrap.wrap(context.window_manager.get('sb_bridge_status', 'Ready to push'),width=42):
        layout.label(text=line)


class SB_PT_Bridge(bpy.types.Panel):
    bl_label = 'three.js Bridge'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Simple Blender'
    bl_order = -10
    def draw(self, context):
        draw(self.layout, context)


class SB_PT_EditBridge(bpy.types.Panel):
    bl_label = 'three.js Bridge'
    bl_space_type = 'SEQUENCE_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'Simple Blender'
    bl_order = -10
    def draw(self, context):
        draw(self.layout, context)


def register():
    for cls in (SB_OT_Push, SB_OT_Browser, SB_PT_Bridge, SB_PT_EditBridge):
        if issubclass(cls,bpy.types.Operator):
            namespace, name=cls.bl_idname.split('.')
            old=bpy.types.Operator.bl_rna_get_subclass_py(namespace.upper()+'_OT_'+name)
        else:
            old = getattr(bpy.types, cls.__name__, None)
        if old:
            bpy.utils.unregister_class(old)
        bpy.utils.register_class(cls)
    for timer in list(getattr(bpy, '_simple_bridge_timers', [])):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
    bpy._simple_bridge_timers = [poll_push]
    if not bpy.app.background:
        bpy.app.timers.register(poll_push, first_interval=0.5)
        try:
            config=configuration()
            path=Path(config['repo'])/'local/simple-bridge/last-startup.json'
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps({'pid':os.getpid(),'file':bpy.data.filepath,'background':False,'scene':bpy.context.scene.name,'pushOperatorRegistered':bool(bpy.ops.simple_blender.push_to_three.get_rna_type()),'viewPanelRegistered':hasattr(bpy.types,'SB_PT_Bridge'),'editPanelRegistered':hasattr(bpy.types,'SB_PT_EditBridge'),'time':time.time()},indent=2))
        except (OSError,ValueError):
            pass


if __name__ == '__main__':
    register()
