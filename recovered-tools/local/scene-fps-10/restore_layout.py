import bpy
for area in bpy.context.screen.areas:
 if area.type=='CONSOLE':area.type=('SEQUENCE_EDITOR' if area.x<10 else 'VIEW_3D') if area.height>400 else 'DOPESHEET_EDITOR'
 if area.type=='DOPESHEET_EDITOR' and area.height<150:area.ui_type='TIMELINE'
bpy.ops.wm.save_mainfile()
