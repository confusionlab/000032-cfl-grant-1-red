import bpy,json
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=str(Path('local/red-escape/live-before.blend').resolve()),use_scripts=False)
r={'scenes':[],'edit':[]}
for s in bpy.data.scenes:
    if s.get('sb_shot'):
        bpy.context.window.scene=s;bpy.context.view_layer.update()
        r['scenes'].append({'name':s.name,'range':[s.frame_start,s.frame_end],'frame':s.frame_current,'camera':s.camera.name,'cameraMatrix':[list(row) for row in s.camera.matrix_world],'lens':s.camera.data.lens,'objects':[{'name':o.name,'source':o.get('sb_source_id'),'world':[list(row) for row in o.matrix_world],'action':o.animation_data.action.name if o.animation_data and o.animation_data.action else None,'range':list(o.animation_data.action.frame_range) if o.animation_data and o.animation_data.action else None} for o in s.objects if o.type=='ARMATURE' or o.name.endswith('.Control')]})
for strip in bpy.data.scenes['00_EDIT'].sequence_editor.strips:
    r['edit'].append({'name':strip.name,'type':strip.type,'start':strip.frame_start,'finalStart':strip.frame_final_start,'finalEnd':strip.frame_final_end,'sourceScene':strip.scene.name if strip.type=='SCENE' else None})
Path('local/red-escape/shot-inspection.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r,indent=2))
