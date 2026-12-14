from pathlib import Path
import json
p=Path(__file__).resolve().parent
code='''import bpy
s=bpy.data.scenes['SH020_Movement'];bpy.context.window.scene=s
rig=next(o for o in s.objects if o.get('sb_source_id')=='red.armature');route=bpy.data.objects['SH020.Red.RunPath']
s.frame_set(286);before=rig.matrix_world.inverted()@s.camera.matrix_world
p=route.data.splines[0].bezier_points[2];p.co.x+=5.;route.data.update_tag();s.frame_set(286);bpy.context.view_layer.update()
after=rig.matrix_world.inverted()@s.camera.matrix_world
error=max(abs(before[r][c]-after[r][c]) for r in range(4) for c in range(4))
assert error<.0001,('Camera relative framing shifted with route turn',error)
result={'cameraFramingRelativeToRedAfterRouteEditError':error,'progressKeyframes':[(list(k.co)) for l in route.animation_data.action.layers for st in l.strips for bag in st.channelbags for f in bag.fcurves for k in f.keyframe_points]}
'''
(p/'follow-test-request.json').write_text(json.dumps({'tool':'execute_blender_code_for_cli','arguments':{'blend_file':str(p/'verified.blend'),'code':code}}))
