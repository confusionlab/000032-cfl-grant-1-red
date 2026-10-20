"""Prepare real S013 stroke paths / unpainted source colors for oil experiments.
Run once normally after export_oil_source_display.py in isolated Blender.
The final Blender paint render is never used as simulation input.
"""
from pathlib import Path
import json,colorsys,math,numpy as np
from PIL import Image
root=Path(__file__).resolve().parents[1];out=root/'public/oil-research';out.mkdir(exist_ok=True)
d=json.loads(Path('C:/Users/Kiha Ahn/Downloads/paint-diagnostics (13).json').read_text(encoding='utf-8'))
source=np.asarray(Image.open(root/'local/research/source-display.png').convert('RGB'));h,w=source.shape[:2];aspect=w/h
surface=np.fromfile(root/'public/shot/surface-red.bin',np.float32).reshape(-1,3)
x0=max(0,float(surface[:,0].min())/aspect-.025);x1=min(1,float(surface[:,0].max())/aspect+.025);y0=max(0,float(surface[:,1].min())-.035);y1=min(1,float(surface[:,1].max())+.035)
crop=[x0,y0,x1,y1];scale=y1-y0;result=[]
for name in ['Shadow','Red']:
 for stroke in d[name]:
  p=stroke['path'];width=stroke['shape'][3]
  points=np.array(p)[:,:2]
  if points[:,0].max()+width<x0*aspect or points[:,0].min()-width>x1*aspect or points[:,1].max()+width<y0 or points[:,1].min()-width>y1:continue
  paths=[[(v[0]-x0*aspect)/scale,(v[1]-y0)/scale] for v in p]
  u,v=stroke['source'][:2];rgb=source[min(h-1,max(0,int((1-v)*h))),min(w-1,max(0,int(u*w)))].astype(float)/255
  # The model has a nearly uniform red material. Give the brush a deterministic
  # palette load, like the existing stroke-color variation, without sampling a
  # finished painting. All research methods receive exactly the same colors.
  if name=='Red':
   seed=stroke['id'];a=math.sin(seed*127.1+13.7)*43758.5453;a-=math.floor(a)
   b=math.sin(seed*311.7+19.2)*21917.121;b-=math.floor(b)
   hue,sat,val=colorsys.rgb_to_hsv(*rgb)
   rgb=np.array(colorsys.hsv_to_rgb((hue+(a-.5)*.045)%1,max(.15,min(1,sat+(b-.5)*.22)),max(.1,min(1,val*(.72+a*.48)))))
  result.append({'id':stroke['id'],'path':paths,'width':width/scale,'color':rgb.tolist(),'pass':stroke['pass'],'role':name})
portrait_aspect=(x1-x0)*aspect/scale
(out/'portrait.json').write_text(json.dumps({'schema':'oil-research-recipe/1','name':'Red portrait — S013 paths','aspect':portrait_aspect,'source':'S013 GPU-generated paths; unpainted source RGB plus deterministic brush-palette variation; no final painting pixels','strokes':result},separators=(',',':')),encoding='utf-8')
baseline=Image.open(root/'local/snapshots/S013-native-atlas-selection/threejs-4k.png');baseline.crop((int(x0*w),int((1-y1)*h),int(x1*w),int((1-y0)*h))).save(out/'s013-portrait-reference.png')
print('OIL_RESEARCH_INPUT',len(result),portrait_aspect,crop,flush=True)
