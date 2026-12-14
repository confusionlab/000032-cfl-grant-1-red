import bpy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path('tools').resolve()))
from verify_red_escape import state
p=Path('local/red-camera-parent');before=state(p/'live-before.blend');after=state(p/'parented.blend')
for kind in ['actions','meshes','bones','poses']:
 for name,value in before[kind].items():assert after[kind][name]==value,(kind,name)
assert before['edit']==after['edit']
s=bpy.data.scenes['SH020_Movement'];c=s.camera
assert c.parent.name=='SH020.Red.CameraOffset' and c.parent.parent.parent.get('sb_source_id')=='red.armature'
assert c.parent.animation_data is None and c.parent.parent.animation_data is None
report={'originalActionsPreserved':True,'allExistingNonCameraPosesAndGeometryPreserved':True,'editPreserved':True,'cameraParentedUnderRed':True,'offsetControlUnkeyed':True}
(p/'verification.json').write_text(json.dumps(report,indent=2));print('ISOLATION_VERIFIED',report,flush=True)
