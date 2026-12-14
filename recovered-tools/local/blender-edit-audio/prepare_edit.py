import bpy, json, runpy, hashlib, sys
from pathlib import Path

repo = Path('/Users/kihaahn/code/000032-cfl-grant-1-red')
folder = Path(bpy.data.filepath).parent
output = folder / 'Simple Blender.synced-staging.blend'
assert not output.exists(), output
master = bpy.data.scenes['00_EDIT']
shots = [bpy.data.scenes[n] for n in ['SH010_Opening', 'SH020_Movement', 'SH030_Ending']]

def fingerprint():
    return hashlib.sha256(repr([
        (o.name, o.type, getattr(o.data, 'name', None),
         tuple(v for row in o.matrix_basis for v in row),
         getattr(getattr(o.animation_data, 'action', None), 'name', None),
         getattr(o.parent, 'name', None))
        for o in sorted(bpy.data.objects, key=lambda o:o.name)
    ]).encode()).hexdigest()

before = fingerprint()
editor = master.sequence_editor_create()
music = [s for s in editor.strips if s.type == 'SOUND' and not s.mute]
assert music, 'No active music in master edit'
original_music = [{k: getattr(s,k) for k in ['name','frame_start','frame_final_start','frame_final_end','frame_offset_start','frame_offset_end','volume','mute']} for s in music]
for s in music:
    assert Path(bpy.path.abspath(s.sound.filepath)).is_file(), s.sound.filepath
    s.show_waveform = True
references = []
for strip in editor.strips:
    if strip.type == 'MOVIE':
        references.append(strip.name)
        strip.mute = True
start = master.frame_start
clips = []
for shot in shots:
    matches = [s for s in editor.strips if s.type == 'SCENE' and s.scene == shot]
    assert len(matches) <= 1, shot.name
    if matches:
        clip = matches[0]
    else:
        clip = editor.strips.new_scene(shot.name, shot, 3, start)
    clip.scene_input = 'CAMERA'
    clip.volume = 0
    clips.append(clip)
    start = int(clip.frame_final_end)
master.frame_end = start - 1
master['sb_sync_scene_music'] = True
module = runpy.run_path(str(repo/'tools/simple_edit_audio.py'))
report = module['sync_music'](master)
assert len(report) == 3, report
for i, record in enumerate(report):
    assert record['frames'] == [1,121], record
    assert record['sourceOffsetFrames'] == i*120, record
    assert record['sharedSound'], record
module['sync_music'](master)
assert all(len([s for s in shot.sequence_editor.strips if s.get(module['MANAGED'])]) == 1 for shot in shots)

# Verify synchronization follows edit timing and mix level, then restore them.
second = clips[1]
second.frame_start += 24
music[0].volume = .75
module['sync_music'](master)
monitor = next(s for s in shots[1].sequence_editor.strips if s.get(module['MANAGED']))
assert monitor.frame_offset_start == 144
assert abs(monitor.volume-.75) < 1e-6
second.frame_start -= 24
second.channel = 3
music[0].volume = original_music[0]['volume']
report = module['sync_music'](master)

for workspace in bpy.data.workspaces:
    if workspace.name == 'Edit':
        workspace.sequencer_scene = master
        workspace.use_scene_time_sync = True
        for screen in workspace.screens:
            for area in screen.areas:
                if area.type == 'CONSOLE':
                    if area.height > 500:
                        area.type = 'VIEW_3D'
                        area.spaces.active.region_3d.view_perspective = 'CAMERA'
                        area.spaces.active.shading.color_type = 'MATERIAL'
                    else:
                        area.type = 'DOPESHEET_EDITOR'
                        area.ui_type = 'TIMELINE'
    elif workspace.name == 'Animate':
        workspace.sequencer_scene = None
        workspace.use_scene_time_sync = False
for i, channel in enumerate(editor.channels):
    channel.name = {1:'Music · master soundtrack',2:'Reference video · muted',3:'Shots · Scene Strips'}.get(channel.number,channel.name)
master.frame_set(1)
shots[0].frame_set(1)
if bpy.context.window:
    bpy.context.window.workspace = bpy.data.workspaces['Edit']
    bpy.context.window.scene = shots[0]
assert fingerprint() == before, 'Authoring object transforms or action links changed'
assert [{k: getattr(s,k) for k in original_music[i]} for i,s in enumerate(music)] == original_music, 'Master music changed'

text = bpy.data.texts.get('Simple Edit Audio.py') or bpy.data.texts.new('Simple Edit Audio.py')
text.clear()
text.write((repo/'tools/simple_edit_audio.py').read_text())
bpy.ops.wm.save_as_mainfile(filepath=str(output), copy=True, relative_remap=False)
(repo/'local/blender-edit-audio/prepared.json').write_text(json.dumps({
    'source':bpy.data.filepath,'output':str(output),'masterFrames':[master.frame_start,master.frame_end],
    'clips':[{'name':s.name,'start':s.frame_final_start,'end':s.frame_final_end,'channel':s.channel,'volume':s.volume} for s in clips],
    'music':report,'preservedMusic':original_music,'mutedReferenceVideo':references,
    'objectFingerprint':before,'timingAndVolumeResyncTest':True,'idempotencyTest':True,
},indent=2))
print('SYNCED_EDIT_PREPARED',str(output))
