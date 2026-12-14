from pathlib import Path
import json,hashlib,shutil,re
from PIL import Image
root=Path(__file__).resolve().parent;repo=root.parent.parent
base=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red')
backup=json.loads((repo/'local/movie-mac-20261020/backup-manifest.json').read_text());hashes={f['path']:f['sha256'] for f in backup['files'] if f['root']=='drive_project'}
records=[]
for scene,folder,pattern in [('dance','Main/Test Render/anm/test_02','Test_dance_02_*.png'),('hug','Main/Test Render/anm/kiss_02','Test_kiss_02_Ink_*.png')]:
 files=sorted((base/folder).glob(pattern));expected=list(range(1,81,4)) if scene=='dance' else list(range(46,138))
 assert [int(re.search(r'(\d+)\.png$',p.name)[1]) for p in files]==expected
 out=root/'drive-blender-frames'/scene;out.mkdir(parents=True,exist_ok=True)
 for path,frame in zip(files,expected):
  data=path.read_bytes();sha=hashlib.sha256(data).hexdigest();assert sha==hashes[path.relative_to(base).as_posix()]
  with Image.open(path) as image:
   assert image.size==(2770,1080);metadata={k:v for k,v in image.info.items() if isinstance(v,(str,int,float))};image.verify()
  dest=out/f'{frame:04d}.png';dest.write_bytes(data)
  records.append({'scene':scene,'frame':frame,'path':str(dest),'drivePath':str(path),'sha256':sha,'metadata':metadata,'existingDriveRender':True})
  print('DRIVE_RENDER_VERIFIED',scene,frame,flush=True)
manifest={'status':'complete','comparisonOnly':True,'source':'Existing original rendered PNGs in Drive; no locally rendered Blender frames used','frames':records,'danceCadence':'20 existing poses, source frames 1,5,...77. Both panels hold each pose for four output frames at 6 fps.','hugCadence':'All 92 existing poses, source frames 46 through 137, at 6 fps.','versions':{'dance':'confusion_grant_02.blend / Scene','hug':'confusion_grant_03.blend / hug'},'versionCaveat':'Existing Dance render uses an earlier scene/camera than the current Three.js 03 port. Originals remain unchanged.'}
(root/'drive-render-manifest.json').write_text(json.dumps(manifest,indent=2));print('DRIVE_RENDER_SEQUENCE_READY',len(records),flush=True)
