import bpy, json, wave, time
from pathlib import Path
import numpy as np

root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/blender-edit-audio')
master=bpy.data.scenes['00_EDIT']
shots=[bpy.data.scenes[n] for n in ['SH010_Opening','SH020_Movement','SH030_Ending']]
sound=next(s.sound for s in master.sequence_editor.strips if s.type=='SOUND' and not s.mute)
assert all(next(s.sound for s in shot.sequence_editor.strips if s.type=='SOUND') == sound for shot in shots)
assert all(s.volume == 0 for s in master.sequence_editor.strips if s.type=='SCENE')
arrays=[]
for workspace in bpy.data.workspaces:
    workspace.sequencer_scene = None
    workspace.use_scene_time_sync = False
for scene in [master,*shots]:
    bpy.context.window.scene=scene
    scene.frame_set(scene.frame_start)
    path=root/(scene.name+'.wav')
    bpy.context.evaluated_depsgraph_get().update()
    print('CONTEXT',scene.name,bpy.context.scene.name,flush=True)
    result=bpy.ops.sound.mixdown('EXEC_DEFAULT',filepath=str(path),check_existing=False,container='WAV',codec='PCM',format='S16',channels='STEREO',mixrate=48000,accuracy=1024)
    print('MIXDOWN',scene.name,result,flush=True)
    expected=44+int((scene.frame_end-scene.frame_start+1)/(scene.render.fps/scene.render.fps_base)*48000)*4
    for _ in range(300):
        if path.exists() and path.stat().st_size >= expected:
            time.sleep(.2)
            break
        time.sleep(.1)
    with wave.open(str(path),'rb') as w:
        assert w.getframerate()==48000
        arrays.append(np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).reshape(-1,w.getnchannels()))
master_pcm=arrays[0]
joined=np.concatenate(arrays[1:])
assert master_pcm.shape == joined.shape,(master_pcm.shape,joined.shape)
diff=master_pcm.astype(np.int32)-joined.astype(np.int32)
result={'savedFile':bpy.data.filepath,'samplesPerScene':[len(a) for a in arrays],'sampleRate':48000,
        'masterVsJoinedShotsMaxError':int(np.max(np.abs(diff))),
        'masterVsJoinedShotsRmsError':float(np.sqrt(np.mean(diff.astype(float)**2))),
        'peakSignal':[int(np.max(np.abs(a.astype(np.int32)))) for a in arrays],
        'sharedSound':True,'masterSceneStripAudioDisabled':True}
assert result['masterVsJoinedShotsMaxError'] <= 2,result
(root/'audio-verification.json').write_text(json.dumps(result,indent=2))
print('AUDIO_SYNC_VERIFIED',result)
