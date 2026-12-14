import bpy
from pathlib import Path
root=Path('local/red-camera-shake').resolve();bpy.ops.wm.open_mainfile(filepath=str(root/'live-after.blend'),use_scripts=False)
scene=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=scene
scene.render.engine='CYCLES';scene.cycles.samples=8
scene.render.resolution_x=768;scene.render.resolution_y=320;scene.render.resolution_percentage=100
scene.render.use_sequencer=False;scene.render.image_settings.file_format='PNG'
scene.frame_start=65;scene.frame_end=112;scene.render.filepath=str(root/'preview-')
bpy.ops.render.render(animation=True)
