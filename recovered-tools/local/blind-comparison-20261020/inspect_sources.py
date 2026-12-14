from pathlib import Path
from PIL import Image,ImageDraw
import subprocess,json,io
base=Path('/Users/kihaahn/Library/CloudStorage/GoogleDrive-hello@confusionlab.com/My Drive/Projects/000032-cfl-grant-1-red/Main/Test Render');out=Path(__file__).resolve().parent
files=[p for folder in ['anm','demo edit'] for p in sorted((base/folder).iterdir()) if p.suffix.lower() in ['.mp4','.mov']]
board=Image.new('RGB',(1440,len(files)*225),'#202124');draw=ImageDraw.Draw(board)
metadata=[]
for row,p in enumerate(files):
 meta=json.loads(subprocess.check_output(['/opt/homebrew/bin/ffprobe','-v','error','-show_entries','format=duration','-of','json',str(p)]));duration=float(meta['format']['duration']);metadata.append({'path':str(p),'duration':duration})
 draw.text((8,row*225+4),p.name,fill='white')
 for col,time in enumerate([0,duration*.5,max(0,duration-.2)]):
  data=subprocess.check_output(['/opt/homebrew/bin/ffmpeg','-v','error','-ss',str(time),'-i',str(p),'-frames:v','1','-vf','scale=480:190:force_original_aspect_ratio=decrease,pad=480:190:(ow-iw)/2:(oh-ih)/2','-f','image2pipe','-vcodec','png','-'])
  board.paste(Image.open(io.BytesIO(data)),(col*480,row*225+27))
 print('INSPECTED',p.name,flush=True)
board.save(out/'source-inventory.jpg',quality=90);(out/'source-movies.json').write_text(json.dumps(metadata,indent=2))
