import csc


def command_name():
    return 'External commands.Temp Importer'


def run(scene):
    from .client_socket import ClientSocket
    client = None
    try:
        client = ClientSocket()
        message = client.receive_message()
        if message.get('import_method') == 'bridge_auto':
            from .bridge_workflow import prepare_character
            def progress(text):
                client.send_message({'status': 'progress', 'message': text})
            response = prepare_character(message, progress)
        else:
            allowed = {'add_model', 'add_model_to_selected', 'import_animation', 'import_animation_to_selected_frames',
                       'import_animation_to_selected_objects', 'import_model', 'import_scene'}
            method = message.get('import_method')
            if method not in allowed:
                raise ValueError('Unknown Cascadeur import mode')
            app = csc.app.get_application()
            loader = app.get_tools_manager().get_tool('FbxSceneLoader').get_fbx_loader(app.current_scene())
            getattr(loader, method)(message['file_path'])
            response = 'SUCCESS'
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
