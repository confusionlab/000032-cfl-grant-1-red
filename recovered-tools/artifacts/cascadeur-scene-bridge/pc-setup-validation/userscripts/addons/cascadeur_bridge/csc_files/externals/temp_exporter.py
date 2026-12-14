import csc


def command_name():
    return 'External commands.Temp Exporter'


def run(scene):
    from .client_socket import ClientSocket
    from . import commons
    from pathlib import Path
    import json
    client = None
    try:
        client = ClientSocket()
        settings = client.receive_message()
        app = csc.app.get_application(); target = app.current_scene()
        loader = app.get_tools_manager().get_tool('FbxSceneLoader').get_fbx_loader(target)
        path = Path(commons.get_export_path(target.name()))
        loader.set_settings(commons.set_export_settings(settings))
        method = settings.get('export_method', 'export_all_objects')
        allowed = {'export_all_objects', 'export_joints', 'export_joints_selected', 'export_joints_selected_frames',
                   'export_joints_selected_objects', 'export_model', 'export_scene_selected',
                   'export_scene_selected_frames', 'export_scene_selected_objects'}
        if method not in allowed:
            raise ValueError('Unknown export mode')
        getattr(loader, method)(str(path))
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError('Cascadeur did not export an FBX. See its Event log.')
        response = [str(path)]
        from .bridge_workflow import storage_directory
        source_path = target.get_path_name()
        for metadata_path in storage_directory().glob('*.json'):
            metadata = json.loads(metadata_path.read_text())
            if source_path and Path(metadata['working_file']).resolve() == Path(source_path).resolve():
                if metadata.get('pending'):
                    raise RuntimeError('The last Blender send did not finish. Send the source character again before importing edits.')
                response = {'status': 'success', 'files': [str(path)], 'frame_start': metadata['frame_start'],
                            'frame_end': metadata['frame_end'], 'baseline_file': metadata['baseline_file'],
                            'source_key': metadata['source_key'], 'character_name': metadata['character_name']}
                break
        client.send_message(response)
    except Exception as exc:
        scene.error('Cascadeur Bridge: ' + str(exc))
        if client:
            try:
                client.send_message({'status': 'error', 'message': str(exc)})
            except OSError:
                pass
    finally:
        if client:
            client.close()
