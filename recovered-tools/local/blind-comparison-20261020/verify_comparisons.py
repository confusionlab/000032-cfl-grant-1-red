from pathlib import Path
import hashlib,json,subprocess
import numpy as np
root=Path(__file__).resolve().parent;repo=root.parent.parent
ffmpeg='/opt/homebrew/bin/ffmpeg';ffprobe='/opt/homebrew/bin/ffprobe'
key=json.loads((root/'answer-key.json').read_text());assert key['dance']['top']!=key['hug']['top']
metadata={}
for name in ['Comparison_Blind.mp4','Comparison_Labeled.mp4']:
    movie=root/name
    info=json.loads(subprocess.check_output([ffprobe,'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(movie)]))
    assert len(info['streams'])==1;s=info['streams'][0]
    assert int(s['nb_read_frames'])==172 and (s['width'],s['height'])==(2770,2164) and s['avg_frame_rate']=='6/1'
    assert abs(float(info['format']['duration'])-172/6)<.001
    subprocess.run([ffmpeg,'-v','error','-i',str(movie),'-f','null','-'],check=True)
    metadata[name]={'frames':172,'resolution':[2770,2164],'fps':6,'duration':172/6,'silent':True,'sha256':hashlib.sha256(movie.read_bytes()).hexdigest(),'bytes':movie.stat().st_size}
    print('VIDEO_VERIFIED',name,flush=True)
def decode(path,index,height):
    raw=subprocess.check_output([ffmpeg,'-v','error','-i',str(path),'-vf',f'select=eq(n\\,{index})','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'])
    return np.frombuffer(raw,np.uint8).reshape(height,2770,3)
checks=[]
for scene,sourceIndex,combinedIndex in [('dance',0,0),('dance',24,24),('dance',76,76),('dance',76,79),('hug',0,80),('hug',21,101),('hug',48,128),('hug',74,154),('hug',91,171)]:
    blind=decode(root/'Comparison_Blind.mp4',combinedIndex,2164)
    labeled=decode(root/'Comparison_Labeled.mp4',combinedIndex,2164)
    errors=[]
    for place in ['top','bottom']:
        y=0 if place=='top' else 1084
        renderer=key[scene][place]
        source=(root/f'blender-comparison-{scene}.mp4') if renderer=='Blender' else (repo/f'local/parity-refinement-20261020/video/{scene}.mp4')
        expectedIndex=combinedIndex if scene=='dance' and renderer=='Blender' else sourceIndex
        expected=decode(source,expectedIndex,1080)
        actual=blind[y:y+1080]
        rmse=float(np.sqrt(np.mean((actual.astype(np.float32)-expected.astype(np.float32))**2)))
        assert rmse<5,(scene,sourceIndex,place,rmse)
        errors.append(rmse)
        # Verify visible labels in both panels; never disclose their mapping in logs.
        region=np.abs(labeled[y+10:y+105,20:270].astype(np.int16)-blind[y+10:y+105,20:270].astype(np.int16))
        assert int(region.sum())>100000
    assert float(np.mean(np.abs(blind[:1080].astype(np.float32)-blind[1084:].astype(np.float32))))>1
    checks.append({'scene':scene,'sourceFrame':sourceIndex+(1 if scene=='dance' else 46),'comparisonIndex':combinedIndex,'panelRmse255':errors,'labelsVisible':True,'distinctPanels':True})
    print('SYNC_VERIFIED',scene,sourceIndex+(1 if scene=='dance' else 46),flush=True)
source=repo/'local/parity-refinement-20261020/source.blend';expected=json.loads((repo/'local/parity-refinement-20261020/source-verification.json').read_text())['sha256']
assert hashlib.sha256(source.read_bytes()).hexdigest()==expected
report={'videos':metadata,'spotChecks':checks,'orderSwappedBetweenScenes':True,'sourceBlendUnchanged':True,'nativeSamples':'Existing Drive settings, unchanged','threeJsSamples':16,'nativeManifestSha256':hashlib.sha256((root/'drive-render-manifest.json').read_bytes()).hexdigest(),'answerKeySeparate':True,'blenderInput':'Existing verified Drive PNGs only','danceUniquePoses':20,'danceMatchingHoldFrames':4,'hugUniquePoses':92,'danceCameraVersionCaveat':True}
(root/'comparison-verification.json').write_text(json.dumps(report,indent=2));print('COMPARISON_VERIFICATION_PASSED',flush=True)
