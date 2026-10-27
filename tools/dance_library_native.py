"""Independent Motion Library command; existing artist projects are never saved/closed."""
import json
import os
from pathlib import Path
import traceback
import csc


def name():
    return 'Motion Library.Copy selected dance'


def require_modify(result):
    if result is False:
        raise RuntimeError('Cascadeur rejected an operation; inspect its event log.')


def select_range(target, frames):
    from common.behavior_operations import get_type_selectable
    target.active_viewport().domain_viewport().set_mode_visualizers(csc.view.ViewportMode.Controller)
    domain=target.domain_scene();model=domain.model_viewer()
    bv,dv=model.behaviour_viewer(),model.data_viewer()
    kinds={'Point','Box','Rigid Body','Limb Direction','Center of Mass'}
    objects=[o for o in model.get_objects() if get_type_selectable(bv,dv,o) in kinds]
    if not objects:
        raise ValueError('This scene has no compatible character controllers')
    def select(_editor,_update,_updater,session):
        session.take_selector().select(set(objects),objects[0])
        session.set_current_frame(0)
    require_modify(domain.modify_with_session('Select Motion Library passage',select))
    domain.get_layers_selector().set_full_selection_by_parts(domain.layers_viewer().all_layer_ids(),0,frames-1)
    return len(objects)


def copy_passage(app,target,frames):
    app.get_scene_manager().set_current_scene(target)
    count=select_range(target,frames)
    app.get_action_manager().call_action('View.Retargeting_Copy')
    model=target.domain_scene().model_viewer();bv=model.behaviour_viewer();dv=model.data_viewer()
    points=[dv.get_data_value(bv.get_behaviour_data(bv.get_behaviour_by_name(bv.get_behaviour_owner(b),'Transform'),'global_position'),0) for b in bv.get_behaviours('Joint')]
    if points:
        import numpy as np
        viewport=target.active_viewport().domain_viewport()
        viewport.camera().set_target(np.asarray((np.min(points,axis=0)+np.max(points,axis=0))*.5,dtype=np.float32))
        viewport.camera().zoom_to_points(points);viewport.set_camera_struct(viewport.camera_struct())
    return count


def prepare_rig(app,root):
    from scripts.blender_bridge.commons import import_fbx
    target=app.get_scene_manager().create_application_scene()
    app.get_scene_manager().set_current_scene(target)
    settings={'up_axis':'Y','bake_animation':True,'euler_filter':False}
    import_fbx(app,target,{'import_method':'import_scene','import_settings':settings},str(root/'rest.fbx'))
    import rig_mode.on as rig_on
    import rig_mode.off as rig_off
    domain=target.domain_scene()
    rig_on.run_raw(domain,[0.,.5,0.])
    editor=app.get_tools_manager().get_tool('RiggingToolWindowTool').editor(target)
    editor.set_is_create_autoposing(True)
    template=Path(__file__).resolve().parents[3]/'autorig_templates/Mixamo_Namespace_Template_New.qrigcasc'
    editor.create_from_qrt_by_fileName(str(template))
    rig_off.run(domain,True,change_view_mode=False)
    if len(domain.model_viewer().behaviour_viewer().get_behaviours('RigInfo'))!=1:
        raise RuntimeError('Quick Rig did not complete; inspect the native event log.')
    import_fbx(app,target,{'import_method':'import_animation','import_settings':settings},str(root/'selection.fbx'))
    return target


def run(_scene):
    from scripts.blender_bridge.client_socket import ClientSocket
    class LibrarySocket(ClientSocket):
        _port=53147
    client=LibrarySocket()
    try:
        request=client.receive_message()
        if request.get('expected_pid')!=os.getpid():
            raise RuntimeError('A different Cascadeur instance answered; no project was changed.')
        app=csc.app.get_application();manager=app.get_scene_manager()
        if request.get('operation')=='capabilities':
            client.send_message({'status':'completed','version':1,'pid':os.getpid()});return
        if request.get('operation')=='open-existing':
            file=Path(request['file']).resolve()
            manifest=json.loads((file.parent/'manifest.json').read_text(encoding='utf-8'))
            if file.name!='Animation.casc' or manifest.get('schema') not in {'animation-roundtrip-1','animation-roundtrip-2'}:
                raise ValueError('Not an existing managed artist project')
            matches=[s for s in manager.scenes() if s.get_path_name() and Path(s.get_path_name()).resolve()==file]
            if matches:manager.set_current_scene(matches[0])
            elif not app.get_data_source_manager().load_scene(str(file)):
                raise RuntimeError('Could not reopen the existing project')
            client.send_message({'status':'completed','opened':str(file)});return
        root=Path(request['folder']).resolve()
        meta=json.loads((root/'selection.json').read_text(encoding='utf-8'))
        if meta['schema']!='dance-library-selection-1' or Path(meta['output']).resolve()!=root:
            raise ValueError('Not a Motion Library selection')
        file=root/'Dance.casc'
        operation=request.get('operation')
        if operation=='prepare':
            if file.exists() or (root/'Reference.casc').exists():
                raise ValueError('This selection already has a native project and will not be overwritten.')
            from scripts.blender_bridge.commons import import_fbx, export_fbx
            settings={'up_axis':'Y','bake_animation':True,'euler_filter':False}
            reference=manager.create_application_scene();manager.set_current_scene(reference)
            import_fbx(app,reference,{'import_method':'import_scene','import_settings':settings},str(root/'selection.fbx'))
            reference.save(str(root/'Reference.casc'))
            export_fbx(app,reference,{'export_method':'export_all_objects','export_settings':settings},str(root/'native-reference.fbx'))
            target=prepare_rig(app,root)
        elif operation=='copy':
            matches=[s for s in manager.scenes() if s.get_path_name() and Path(s.get_path_name()).resolve()==file]
            if len(matches)==1:
                target=matches[0]
            else:
                if not app.get_data_source_manager().load_scene(str(file)):
                    raise RuntimeError('Could not open the selection project')
                target=manager.current_scene()
        elif operation=='verify-paste' and (root/'verify-copy.json').is_file():
            from scripts.dance_library_probe import verify_paste
            client.send_message(dict(status='completed',**verify_paste(app,root,meta)));return
        else:
            raise ValueError('Unknown Motion Library operation')
        model=target.domain_scene().model_viewer();bv=model.behaviour_viewer();dv=model.data_viewer()
        frames=dv.get_animation_size()
        if frames!=meta['frames']:
            raise ValueError(f'Native timing changed: {frames} frames, expected {meta["frames"]}')
        controls=copy_passage(app,target,frames)
        if operation=='prepare':
            from scripts.blender_bridge.commons import export_fbx
            settings={'up_axis':'Y','bake_animation':True,'euler_filter':False}
            export_fbx(app,target,{'export_method':'export_all_objects','export_settings':settings},str(root/'native-verification.fbx'))
            target.save(str(file))
        client.send_message({'status':'completed','native':str(file),'frames':frames,'joints':len(bv.get_behaviours('Joint')),
            'rigs':len(bv.get_behaviours('RigInfo')),'controllers':controls,'copied':True})
    except Exception:
        client.send_message({'status':'error','message':traceback.format_exc()})
    finally:
        client.close()
