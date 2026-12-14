import bpy, json, wave, time, runpy
from pathlib import Path
import numpy as np

root=Path('/Users/kihaahn/code/000032-cfl-grant-1-red/local/blender-edit-audio')
scenes=[bpy.data.scenes[n] for n in ['00_EDIT','SH010_Opening','SH020_Movement','SH030_Ending']]
for source in scenes[0].sequence_editor.strips:
    if source.type=='SOUND':
        source.sound.use_memory_cache=True
saved=[(w,w.sequencer_scene,w.use_scene_time_sync) for w in bpy.data.workspaces]
for w,_,_ in saved:
    w.sequencer_scene=None
    w.use_scene_time_sync=False
state={'index':0,'waiting':False,'arrays':[],'started':time.monotonic()}

def step():
    try:
        if time.monotonic()-state['started']>120:
            raise RuntimeError('Audio mixdown did not finish')
        if state['index']==len(scenes):
            arrays=state['arrays']; joined=np.concatenate(arrays[1:]); master=arrays[0]
            assert master.shape==joined.shape,(master.shape,joined.shape)
            delta=master.astype(np.int32)-joined.astype(np.int32)
            result={'samplesPerScene':[len(a) for a in arrays],'sampleRate':48000,'maxError':int(np.abs(delta).max()),'rmsError':float(np.sqrt(np.mean(delta.astype(float)**2))),'peakSignal':[int(np.abs(a.astype(np.int32)).max()) for a in arrays]}
            assert result['maxError']<=2,result
            (root/'audio-verification.json').write_text(json.dumps(result,indent=2))
            for w,s,v in saved:
                w.sequencer_scene=s;w.use_scene_time_sync=v
            bpy.ops.wm.quit_blender()
            return None
        scene=scenes[state['index']]
        path=root/('gui-'+scene.name+'.wav')
        expected=int((scene.frame_end-scene.frame_start+1)/(scene.render.fps/scene.render.fps_base)*48000)
        if state['waiting']:
            if not path.exists() or path.stat().st_size < expected*4+44:
                return .2
            with wave.open(str(path),'rb') as f:
                data=np.frombuffer(f.readframes(f.getnframes()),dtype=np.int16).reshape(-1,f.getnchannels())
            if len(data)<expected:
                return .2
            state['arrays'].append(data[:expected].copy());state['index']+=1;state['waiting']=False
            return .2
        bpy.context.window.scene=scene
        scene.frame_set(scene.frame_start)
        bpy.context.view_layer.update()
        if path.exists():
            path.unlink()
        result=bpy.ops.sound.mixdown('INVOKE_DEFAULT',filepath=str(path),check_existing=False,container='WAV',codec='PCM',format='S16',channels='STEREO',mixrate=48000)
        print('GUI_MIXDOWN',scene.name,result,flush=True)
        state['waiting']=True
        return .2
    except Exception as error:
        (root/'audio-verification-error.json').write_text(json.dumps({'error':str(error),'state':{k:v for k,v in state.items() if k!='arrays'}},indent=2))
        bpy.ops.wm.quit_blender()
        return None

bpy.app.timers.register(step,first_interval=1)
