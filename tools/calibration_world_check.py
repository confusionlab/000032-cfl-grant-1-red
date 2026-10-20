import bpy,json,numpy as np
from pathlib import Path
r=Path(__file__).resolve().parents[1];bpy.ops.wm.open_mainfile(filepath=str(r/'local/blender-source.blend'),load_ui=False)
p=r/'public/calibration/calibration.json';m=json.loads(p.read_text(encoding='utf-8'));m['cameraInverse']=np.array(bpy.context.scene.camera.matrix_world.inverted()).T.reshape(-1).tolist()
for l in m['layers']:
 l['worldPositions']=l['name'].lower()+'-world.bin';(r/'public/calibration'/l['worldPositions']).write_bytes((r/'local'/('render-'+l['name'].lower()+'-positions.bin')).read_bytes())
p.write_text(json.dumps(m,indent=2),encoding='utf-8')
