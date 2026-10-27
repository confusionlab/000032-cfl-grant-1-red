"""Disposable native clipboard test. Install temporarily as scripts.dance_library_probe."""
import json
from pathlib import Path
import numpy as np
import csc


def verify_paste(app, root, meta):
    from scripts.dance_library import select_range, copy_passage, prepare_rig, require_modify
    from scripts.blender_bridge.commons import import_fbx
    manager=app.get_scene_manager()
    matches=[s for s in manager.scenes() if s.get_path_name() and Path(s.get_path_name()).resolve()==root/'Dance.casc']
    if matches:
        source=matches[0]
    else:
        if not app.get_data_source_manager().load_scene(str(root/'Dance.casc')):
            raise RuntimeError('Could not open library validation source')
        source=manager.current_scene()
    frames=meta['frames']
    def samples(target):
        model=target.domain_scene().model_viewer();bv=model.behaviour_viewer();dv=model.data_viewer()
        return {model.get_object_name(bv.get_behaviour_owner(j)): np.asarray([dv.get_data_value(bv.get_behaviour_data(bv.get_behaviour_by_name(bv.get_behaviour_owner(j),'Transform'),'global_position'),f).copy() for f in range(frames)]) for j in bv.get_behaviours('Joint')}
    expected=samples(source)
    # A separate generated rig has new object identities and the same native
    # control interpretation. Perturb an actual controller before pasting.
    target=prepare_rig(app,root);domain=target.domain_scene();model=domain.model_viewer()
    bv,dv=model.behaviour_viewer(),model.data_viewer()
    point=next(bv.get_behaviour_owner(b) for b in bv.get_behaviours('Point') if model.get_object_name(bv.get_behaviour_owner(b))=='mixamorig:LeftHand_MainPoint')
    data=bv.get_behaviour_data(bv.get_behaviour_by_name(point,'Transform'),'global_position')
    values=[dv.get_data_value(data,f).copy() for f in range(frames)]
    def perturb(editor,_update,updater):
        layers=[key for key,layer in domain.layers_viewer().layers_map().items() if point in layer.obj_ids]
        for layer in layers:
            for f in range(frames):editor.layers_editor().set_fixed_interpolation_or_key_if_need(layer,f,True)
        editor.layers_editor().normalize_sections(domain)
        for f,value in enumerate(values):
            editor.data_editor().set_data_value(data,f,value+np.asarray([10.,0.,0.],dtype=np.float32));updater.run_update({data},f)
    require_modify(domain.modify_update('Disposable clipboard perturbation',perturb))
    before=samples(target);changed=max(float(np.max(np.linalg.norm(before[k]-expected[k],axis=-1))) for k in expected)
    copy_passage(app,source,frames)
    manager.set_current_scene(target);select_range(target,frames)
    app.get_action_manager().call_action('View.Retargeting_Paste')
    after=samples(target)
    error=max(float(np.max(np.linalg.norm(after[k]-expected[k],axis=-1))) for k in expected)
    # Qualify editing transfer at a 1 cm bound across every joint/frame.
    # Cascadeur's retargeter is a solver, not lossless raw curve transport.
    report={'clipboardVerified':error<1.,'toleranceCm':1.,'frames':frames,'joints':len(expected),'fixtureChangeCm':changed,'pasteErrorCm':error,'targetHasAutoPosing':True}
    (root/'clipboard-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    assert changed>1,('Target fixture was already identical',changed)
    assert error<1.,report
    target.save(str(root/'PasteValidation.casc'))
    copy_passage(app,source,frames)
    return report
