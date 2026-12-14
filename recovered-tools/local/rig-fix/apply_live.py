import bpy, json, sys, shutil, importlib
from pathlib import Path
from datetime import datetime

repo=Path('/Users/kihaahn/code/000032-cfl-grant-1-red')
target=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Simple Blender/Simple Blender.blend')
assert Path(bpy.data.filepath).resolve()==target.resolve()
assert (repo/'local/rig-fix/review/verification.json').is_file()
stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
live_backup=target.with_name('Simple Blender.before-main-rig-live-'+stamp+'.blend')
saved_backup=target.with_name('Simple Blender.before-main-rig-saved-'+stamp+'.blend')
shutil.copy2(target,saved_backup)
bpy.ops.wm.save_as_mainfile(filepath=str(live_backup),copy=True,check_existing=False,compress=True)
sys.path.insert(0,str(repo/'tools'))
import simple_blender_tools, simple_character_rig, verify_simple_character
importlib.reload(simple_blender_tools)
importlib.reload(simple_character_rig)
before=verify_simple_character.state()
cls=simple_character_rig.SB_OT_RepairMainRig
old=bpy.types.Operator.bl_rna_get_subclass_py('SIMPLE_BLENDER_OT_repair_main_rig')
if old:bpy.utils.unregister_class(old)
bpy.utils.register_class(cls)
assert bpy.ops.simple_blender.repair_main_rig()=={'FINISHED'}
assert verify_simple_character.state()==before, 'Author transforms/poses/colors changed; recovery snapshot retained'
simple_blender_tools.register()
text=bpy.data.texts.get('Simple Blender Tools.py') or bpy.data.texts.new('Simple Blender Tools.py')
text.clear();text.write((repo/'tools/simple_blender_tools.py').read_text())
# Present the repaired base rig in the current Assets workspace.
bpy.context.window.scene=bpy.data.scenes['01_ASSETS']
for obj in bpy.context.view_layer.objects:obj.select_set(False)
rig=bpy.data.objects['Human.Rig'];rig.hide_set(False);rig.select_set(True);rig.show_in_front=True
bpy.context.view_layer.objects.active=rig
if bpy.context.area and bpy.context.area.type=='CONSOLE':bpy.context.area.type='VIEW_3D'
area=bpy.context.area
if area and area.type=='VIEW_3D':
    region=next(r for r in area.regions if r.type=='WINDOW')
    with bpy.context.temp_override(area=area,region=region):
        bpy.ops.view3d.view_selected(use_all_regions=False)
bpy.ops.wm.save_as_mainfile(filepath=str(target),check_existing=False,compress=True)
provenance_path=target.parent/'source-provenance.json'
provenance=json.loads(provenance_path.read_text())
provenance['mainRigRepair']={'revision':simple_character_rig.REVISION,'standard':'Mixamo 65-bone humanoid','liveBackup':str(live_backup),'savedBackup':str(saved_backup),'verification':str(repo/'local/rig-fix/review/verification.json'),'marionetteRuntimeTested':False,'animaticaSkeletonReader':'passed for base/Red/Black'}
provenance_path.write_text(json.dumps(provenance,indent=2))
(repo/'local/rig-fix/installed.json').write_text(json.dumps(provenance['mainRigRepair'],indent=2))
print('LIVE_STANDARD_RIG_INSTALLED',str(target),flush=True)
