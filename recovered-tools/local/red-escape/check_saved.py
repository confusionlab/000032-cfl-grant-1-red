import bpy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path('tools').resolve()))
from verify_red_escape import state
root=Path('local/red-escape')
record=json.loads((root/'installed.json').read_text())
assert state(root/'live-after.blend')==state(record['file']),'Saved authoring file differs from verified live copy'
(root/'saved-verification.json').write_text(json.dumps({'savedAuthoringFileMatchesVerifiedLiveCopy':True,'file':record['file']},indent=2))
print('SAVED_FILE_VERIFIED',record['file'],flush=True)
