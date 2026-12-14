import bpy,sys
from pathlib import Path
root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red')
sys.path.insert(0,str(root/'tools'))
from geometry_red_camera_shake import layout_nodes
layout_nodes(bpy.data.node_groups['Camera Shake · Red'])
exec(compile((root/'local/geometry-camera-shake/finish_live.py').read_text(),'finish_live.py','exec'))
