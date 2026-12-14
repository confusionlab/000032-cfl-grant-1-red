import bpy
from pathlib import Path
p=Path('local/red-escape').resolve();bpy.ops.wm.open_mainfile(filepath=str(p/'escape-v2.blend'),use_scripts=False)
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
s.render.engine='CYCLES';s.cycles.samples=8;s.render.resolution_x=768;s.render.resolution_y=320;s.render.resolution_percentage=100;s.render.use_sequencer=False
s.render.image_settings.file_format='PNG';s.frame_start=1;s.frame_end=120;s.render.filepath=str(p/'preview-frames'/ '');bpy.ops.render.render(animation=True)
