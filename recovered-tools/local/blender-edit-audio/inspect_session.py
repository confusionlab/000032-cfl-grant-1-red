import bpy, json
from pathlib import Path

def strip_info(s):
    result = {k: getattr(s, k, None) for k in ['name', 'type', 'channel', 'frame_start', 'frame_final_start', 'frame_final_end', 'frame_duration', 'frame_offset_start', 'frame_offset_end', 'mute', 'volume', 'use_sequence', 'scene_input', 'use_scene']}
    result['scene'] = getattr(getattr(s, 'scene', None), 'name', None)
    result['sound'] = getattr(getattr(s, 'sound', None), 'filepath', None)
    result['properties'] = list(s.bl_rna.properties.keys())
    return result

report = {
    'file': bpy.data.filepath,
    'dirty': bpy.data.is_dirty,
    'active': bpy.context.scene.name,
    'scenes': [{
        'name': s.name, 'frames': [s.frame_start, s.frame_end],
        'fps': s.render.fps / s.render.fps_base,
        'strips': [strip_info(t) for t in s.sequence_editor.strips] if s.sequence_editor else [],
        'editor_properties': list(s.sequence_editor.bl_rna.properties.keys()) if s.sequence_editor else [],
    } for s in bpy.data.scenes],
    'workspaces': [{'name': w.name, 'properties': list(w.bl_rna.properties.keys())} for w in bpy.data.workspaces],
    'areas': [{'type': a.type, 'ui_type': a.ui_type, 'x': a.x, 'y': a.y, 'width': a.width, 'height': a.height} for a in bpy.context.screen.areas] if bpy.context.screen else [],
}
Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/blender-edit-audio/session-inspect.json').write_text(json.dumps(report, indent=2))
print('SCENE_AUDIO_INSPECTED')
