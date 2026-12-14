from pathlib import Path
import hashlib,json,subprocess
root=Path(__file__).resolve().parent;cap=root/'video';ffmpeg='/opt/homebrew/bin/ffmpeg';ffprobe='/opt/homebrew/bin/ffprobe'
output=root/'CFL_Red_Dance_and_Hug_ThreeJS_Refined.mp4'
listing=root/'concat.txt';listing.write_text(''.join(f"file '{(cap/(scene+'.mp4')).resolve()}'\n" for scene in ['dance','hug']))
subprocess.run([ffmpeg,'-v','error','-y','-f','concat','-safe','0','-i',str(listing),'-c','copy','-movflags','+faststart',str(output)],check=True)
info=json.loads(subprocess.check_output([ffprobe,'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(output)]));s=next(x for x in info['streams'] if x['codec_type']=='video')
assert int(s['nb_read_frames'])==172 and (s['width'],s['height'])==(2770,1080) and s['avg_frame_rate']=='6/1'
assert len(info['streams'])==1 and abs(float(info['format']['duration'])-172/6)<.001
subprocess.run([ffmpeg,'-v','error','-i',str(output),'-f','null','-'],check=True)
checks=[]
for n,scene,index in [(0,'dance',0),(79,'dance',79),(80,'hug',0),(171,'hug',91)]:
    rgb=subprocess.check_output([ffmpeg,'-v','error','-i',str(output),'-vf',f'select=eq(n\\,{n})','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'])
    actual=hashlib.sha256(rgb).hexdigest();individual=json.loads((root/f'{scene}-raw-verification.json').read_text())
    expected=next(x['decodedPixelsSha256'] for x in individual['encodedChecks'] if x['index']==index)
    assert actual==expected,(n,scene,index)
    checks.append({'index':n,'scene':scene,'sceneIndex':index,'decodedPixelsSha256':actual,'matchesIndividualClip':True})
report={'combined':{'path':str(output),'frames':172,'fps':6,'duration':172/6,'resolution':[2770,1080],'silent':True,'samples':16,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'bytes':output.stat().st_size,'checks':checks},'clips':{scene:json.loads((root/f'{scene}-raw-verification.json').read_text()) for scene in ['dance','hug']}}
(root/'video-verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report['combined'],indent=2))
