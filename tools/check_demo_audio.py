import bpy,sys,json
from pathlib import Path
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--')+1],load_ui=False,use_scripts=False)
r={'sounds':[s.name for s in bpy.data.sounds],'scenes':[]}
for name in ['dance','hug']:
 s=bpy.data.scenes[name];editor=s.sequence_editor
 strips=list(getattr(editor,'strips_all',[])) if editor else []
 r['scenes'].append({'name':name,'hasSequenceEditor':editor is not None,'properties':[p.identifier for p in editor.bl_rna.properties] if editor else [],'strips':[(x.name,x.type) for x in strips],'soundStrips':[x.name for x in strips if x.type=='SOUND']})
Path(__file__).resolve().parents[1].joinpath('local/video/source-audio-check.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print('AUDIO_CHECK',json.dumps(r),flush=True)
