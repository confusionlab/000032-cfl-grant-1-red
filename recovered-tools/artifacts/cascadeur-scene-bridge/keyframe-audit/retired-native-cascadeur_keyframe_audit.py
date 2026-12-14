import csc,json
from pathlib import Path
def run(scene):
    app=csc.app.get_application();target=app.current_scene();sc=target.domain_scene();lv=sc.layers_viewer();mv=sc.model_viewer()
    result={'path':target.get_path_name(),'name':target.name(),'frame':sc.get_current_frame(),'size':sc.data_viewer().get_animation_size(),'layers':[]}
    for key,layer in lv.layers_map().items():
        keys=list(layer.key_frame_indices())
        result['layers'].append({'name':layer.header.name,'objects':[mv.get_object_name(o) for o in layer.obj_ids][:8],'keys':len(keys),'first_keys':keys[:15],'last_keys':keys[-5:],'sections':[{ 'frame':p,'key':s.key is not None,'interpolation':str(s.interval.interpolation)} for p,s in list(layer.sections.items())[:10]]})
    Path('/Users/kihaahn/code/000032-cfl-grant-1-red/artifacts/cascadeur-scene-bridge/keyframe-audit/cascadeur.json').write_text(json.dumps(result,indent=2))
