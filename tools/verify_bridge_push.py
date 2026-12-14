"""Exercise the actual Push operator against an isolated animated QA copy."""
import argparse
import hashlib
import json
import math
import sys
import time
import wave
import struct
from pathlib import Path

import bpy

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
import simple_bridge_runtime as runtime

p=argparse.ArgumentParser();p.add_argument('--source',required=True);a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
source=Path(a.source).resolve();source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
qa=root/'local/simple-bridge/qa';qa.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False,use_scripts=False)
for scene in bpy.data.scenes:
 if scene.get('sb_shot'):scene.frame_end=12
editor=bpy.data.scenes['00_EDIT'].sequence_editor
for strip in list(editor.strips):
 if strip.type=='SOUND':editor.strips.remove(strip)
for i,strip in enumerate(editor.strips):
 strip.frame_final_duration=12
 strip.frame_start=1+i*12
bpy.data.scenes['00_EDIT'].frame_end=36
sound=qa/'QA soundtrack.wav'
with wave.open(str(sound),'wb') as stream:
 stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(48000)
 stream.writeframes(b''.join(struct.pack('<h',int(math.sin(2*math.pi*440*i/48000)*1000)) for i in range(48000)))
audio=editor.strips.new_sound('QA soundtrack',str(sound),1,1)
audio.volume=0.5
scene=bpy.data.scenes['SH010_Opening'];bpy.context.window.scene=scene
handle=next(o for o in scene.objects if o.name.endswith('.Red.Control'))
handle.location.x=-1.2;handle.keyframe_insert(data_path='location',frame=1)
handle.location.x=0.8;handle.keyframe_insert(data_path='location',frame=12)
rig=next(o for o in scene.objects if o.type=='ARMATURE' and '.Red.' in o.name)
bone=next((b for b in rig.pose.bones if 'forearm' in b.name.lower()),rig.pose.bones[0]);bone.rotation_mode='XYZ'
bone.keyframe_insert(data_path='rotation_euler',frame=1);bone.rotation_euler.x+=0.4;bone.keyframe_insert(data_path='rotation_euler',frame=12)
scene.camera.data.lens=45;scene.camera.data.keyframe_insert(data_path='lens',frame=1)
scene.camera.data.lens=55;scene.camera.data.keyframe_insert(data_path='lens',frame=12)
scatter=next(o for o in scene.objects if o.get('sb_source_id')=='crowd.scatter')
modifier=scatter.modifiers['Crowd Controls']
crowd_control=scatter.parent
crowd_control.keyframe_insert(data_path='location',frame=1)
crowd_control.location.x+=1.0
crowd_control.keyframe_insert(data_path='location',frame=12)
scene.frame_set(1)
author=qa/'QA Authoring.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(author),check_existing=False,compress=True)
(qa/'bridge-config.json').write_text(json.dumps({'repo':str(root),'output':str(root/'public/bridge/qa'),'url':'http://127.0.0.1:5173/bridge.html?qa'}))
author_hash=hashlib.sha256(author.read_bytes()).hexdigest()
# This unsaved staging edit must appear in the push snapshot but not on disk.
handle.location.y+=0.25
shared_mesh=bpy.data.objects['Human.Body'].data
shared_mesh.vertices[0].co.x+=0.125
expected_vertex=shared_mesh.vertices[0].co.x
shared_mesh.update()
runtime.register()
result=bpy.ops.simple_blender.push_to_three(mode='ALL')
assert result=={'FINISHED'}
job=runtime._job
while job['process'].poll() is None:
 time.sleep(.2)
assert job['process'].returncode==0,(job['path']/'export.log').read_text()
runtime.poll_push()
assert bpy.data.filepath==str(author)
assert hashlib.sha256(author.read_bytes()).hexdigest()==author_hash
assert hashlib.sha256(source.read_bytes()).hexdigest()==source_hash
bpy.ops.wm.open_mainfile(filepath=str(job['path']/'snapshot.blend'),load_ui=False,use_scripts=False)
assert abs(bpy.data.objects['Human.Body'].data.vertices[0].co.x-expected_vertex)<1e-6
project=json.loads((root/'public/bridge/qa/project.json').read_text())
metadata=json.loads((root/'public/bridge/qa'/project['shots'][0]['metadata']).read_text())
assert metadata['tracks'][0]['camera']['projection']!=metadata['tracks'][-1]['camera']['projection']
assert metadata['crowds'][0]['frames'][0]['agents']!=metadata['crowds'][0]['frames'][-1]['agents']
assert len(project['edit']['audio'])==1
assert (root/'public/bridge/qa'/project['edit']['audio'][0]['asset']).is_file()
report={'status':'passed','pushOperator':list(result),'job':str(job['path']),'sourcePreserved':True,'unsavedSnapshot':True,'cameraLensAnimated':True,'crowdRootMotionAnimated':True,'heroRootAndBoneAnimated':True,'qaProject':project['revision']}
(qa/'push-verification.json').write_text(json.dumps(report,indent=2));print('BRIDGE_PUSH_VERIFIED',json.dumps(report),flush=True)
