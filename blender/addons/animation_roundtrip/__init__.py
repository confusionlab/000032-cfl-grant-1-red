# SPDX-License-Identifier: GPL-3.0-or-later
"""Two buttons around the unmodified upstream Cascadeur Bridge 1.2.0."""
bl_info = {'name': 'Animation Roundtrip', 'author': 'Confusion Lab',
           'version': (0, 4, 3), 'blender': (5, 2, 0),
           'location': 'View3D > Sidebar > Animation', 'category': 'Animation'}

import importlib
import json
from pathlib import Path
import shutil
import subprocess
import time

import bpy
from bpy.app.handlers import persistent
from .common import (fingerprint, folder, validate, write_json, group_fingerprint, group_folder,
                     character_info, legacy_group_fingerprint, relative_action)
from .common import pose_defaults, restore_pose_defaults
from .audio import plan_scene
from .keyframes import plan as keyframe_plan, POLICY as KEYFRAME_POLICY
from .links import inspect as inspect_link, send_plan

_running = None
_status = 'Select a character, then Send to Cascadeur'
_status_scope = None
_preview_cache = {}
_preview_requests = {}
_preview_generation = 0
_preview_changed = 0.0
_preview_tracked = set()


def selection_scope(source, scene, rigs):
    return (source, scene.name, tuple(rig.name for rig in rigs))


@persistent
def invalidate_preview(_scene=None, depsgraph=None):
    global _preview_generation, _preview_changed
    if depsgraph is not None and not any(update.id.original.as_pointer() in _preview_tracked
                                         for update in depsgraph.updates):
        return
    _preview_generation += 1
    _preview_changed = time.monotonic()


def link_preview(context, rigs):
    """Only cheap filesystem inspection in draw; fingerprinting runs in the timer."""
    source, scene = bpy.data.filepath, context.scene
    if not source:
        return {'action': 'blocked', 'label': 'Save Blender file first', 'detail': '', 'file': None, 'exists': False}
    link = inspect_link(group_folder(source, scene, rigs))
    basic = dict(link, **send_plan(link, None, KEYFRAME_POLICY))
    if basic['action'] != 'checking':
        return basic
    tracked = {scene.as_pointer()}
    for rig in rigs:
        obj = rig
        while obj:
            tracked.add(obj.as_pointer())
            if obj.data:
                tracked.add(obj.data.as_pointer())
            if obj.animation_data and obj.animation_data.action:
                tracked.add(obj.animation_data.action.as_pointer())
            obj = obj.parent
    _preview_tracked.update(tracked)
    scope = selection_scope(source, scene, rigs)
    # Receipt contents and file existence can change independently of Blender.
    token = (tuple(sorted(tracked)), _preview_generation, scene.frame_start, scene.frame_end,
             scene.render.fps, scene.render.fps_base, json.dumps(link, sort_keys=True))
    cached = _preview_cache.get(scope)
    if cached and cached[0] == token:
        return cached[1]
    _preview_requests[scope] = (token, link)
    return basic


def refresh_link_previews():
    if _running or time.monotonic()-_preview_changed < .35:
        return
    if any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows):
        return
    # Bound background work and discard obsolete selections after rapid clicks.
    while len(_preview_requests) > 8:
        del _preview_requests[next(iter(_preview_requests))]
    if not _preview_requests:
        return
    scope = next(reversed(_preview_requests))
    token, link = _preview_requests.pop(scope)
    source, scene_name, names = scope
    scene = bpy.data.scenes.get(scene_name)
    if source != bpy.data.filepath or not scene:
        return
    rigs = [scene.objects.get(name) for name in names]
    if not all(rigs):
        return
    try:
        result = dict(link, **send_plan(link, legacy_group_fingerprint(scene, rigs), KEYFRAME_POLICY))
    except Exception as exc:
        result = dict(link, action='blocked', label='Cannot check link', detail=str(exc))
    _preview_cache[scope] = (token, result)
    while len(_preview_cache) > 8:
        del _preview_cache[next(iter(_preview_cache))]


def character(context):
    obj = context.object
    if obj and obj.type == 'ARMATURE':
        return obj
    if obj and obj.type == 'MESH':
        matches = {m.object for m in obj.modifiers if m.type == 'ARMATURE' and m.object}
        if len(matches) == 1:
            return matches.pop()
    raise ValueError('Select the character mesh or its armature first.')


def characters(context):
    rigs = set()
    for obj in context.selected_objects:
        if obj.type == 'ARMATURE':
            rigs.add(obj)
        elif obj.type == 'MESH':
            matches = {m.object for m in obj.modifiers if m.type == 'ARMATURE' and m.object}
            if len(matches) > 1:
                raise ValueError('A selected mesh has more than one character armature.')
            rigs.update(matches)
    if not rigs:
        raise ValueError('Select one or both character meshes or armatures first.')
    if len(rigs) > 2:
        raise ValueError('This workflow supports up to two characters per transfer.')
    return sorted(rigs, key=lambda rig: rig.name)


def launch(context, operation):
    global _running, _status, _status_scope
    if _running:
        raise ValueError('A transfer is already running.')
    if not bpy.data.filepath:
        raise ValueError('Save this Blender file once before its first transfer.')
    if context.mode != 'OBJECT':
        raise ValueError('Switch to Object Mode before transferring.')
    rigs, scene = characters(context), context.scene
    for rig in rigs:
        validate(rig)
    source = bpy.data.filepath
    audio_plan = plan_scene(scene, source) if operation != 'return' else None
    signature = group_fingerprint(scene, rigs)
    export_signature = legacy_group_fingerprint(scene, rigs)
    home = group_folder(source, scene, rigs)
    home.mkdir(parents=True, exist_ok=True)
    receipt = home / 'current.json'
    link = inspect_link(home)
    current = link['current']
    decision = send_plan(link, export_signature, KEYFRAME_POLICY)
    legacy = bool(current and current.get('signature_version') != 'pose-v1')
    module = 'bl_ext.user_default.cascadeur_bridge'
    if module not in context.preferences.addons:
        raise ValueError('Enable upstream Cascadeur Bridge 1.2.0 first.')
    handler = importlib.import_module(module + '.utils.csc_handling').CascadeurHandler()
    executable = handler.csc_exe_path_addon_preference
    if not handler.is_csc_exe_path_valid or not handler.is_csc_bridge_installed:
        raise ValueError('Configure the official bridge Cascadeur setup first.')
    # A separate command; none of the installed upstream files are changed.
    native = Path(handler.commands_path) / 'animation_roundtrip.py'
    native_source = Path(__file__).with_name('native.py')
    if not native.exists() or native.read_bytes() != native_source.read_bytes():
        shutil.copy2(native_source, native)
        raise ValueError('Setup updated. Restart the configured Cascadeur once, then click Send again.')
    if operation == 'return':
        if not current or (not legacy and signature not in {current['source_signature'], current.get('applied_signature')}):
            raise ValueError('Select the same character(s) sent together. If bone animation changed since Send, send again to create a safe new revision.')
        root = Path(current['revision'])
    elif decision['action'] == 'blocked':
        raise ValueError(decision['detail'])
    elif decision['action'] == 'open':
        root = Path(current['revision'])
        operation = 'open'
    else:
        root = home / ('v-' + time.strftime('%Y%m%d-%H%M%S') + '-' + str(time.time_ns())[-6:])
        root.mkdir()
        start, end = scene.frame_start, scene.frame_end
        meta = {'schema': 'animation-roundtrip-1', 'source': source, 'scene': scene.name,
                'rig': rigs[0].name, 'start': start, 'end': end, 'fps': scene.render.fps / scene.render.fps_base,
                'source_signature': signature}
        meta.update(signature_version='pose-v1', export_signature=export_signature)
        meta['audio'] = audio_plan
        meta['keyframes'] = keyframe_plan(scene, rigs)
        if len(rigs) > 1:
            meta.update(schema='animation-roundtrip-2', characters=[character_info(rig) for rig in rigs])
        write_json(root / 'manifest.json', meta)
        # copy=True preserves the artist's filename and unsaved edits in memory.
        bpy.ops.wm.save_as_mainfile(filepath=str(root / 'snapshot.blend'), copy=True)
        current = {'revision': str(root), 'source_signature': signature,
                   'export_signature': export_signature, 'signature_version': 'pose-v1',
                   'keyframe_policy': KEYFRAME_POLICY}
        legacy = False
        operation = 'prepare'
    if not (root / 'snapshot.blend').exists():
        raise ValueError('Transfer backup is missing. Restore it before continuing.')
    stamp = str(time.time_ns())
    result = root / ('result-' + stamp + '.json')
    job = root / ('job-' + stamp + '.json')
    write_json(job, {'operation': operation, 'revision': str(root), 'executable': executable, 'result': str(result),
                     'audio_plan': audio_plan,
                     'verify_legacy_pose': legacy and operation == 'return', 'pose_signature': signature,
                     'legacy_source_signature': current['source_signature'],
                     'legacy_applied_signature': current.get('applied_signature')})
    log = (root / ('log-' + stamp + '.txt')).open('w', encoding='utf-8')
    try:
        process = subprocess.Popen([bpy.app.binary_path, '--background', str(root / 'snapshot.blend'),
                                    '--python', str(Path(__file__).with_name('worker.py')), '--', str(job)],
                                   stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    finally:
        log.close()
    _running = {'process': process, 'result': result, 'receipt': receipt, 'current': current,
                'source': source, 'scene': scene.name, 'rig': rigs[0].name,
                'rigs': [rig.name for rig in rigs], 'signature': signature,
                'operation': operation, 'started': time.monotonic()}
    _status = 'Sending and preparing rig...' if operation == 'prepare' else ('Opening Cascadeur...' if operation == 'open' else 'Importing animation...')
    _status_scope = selection_scope(source, scene, rigs)
    return _running


def finish(job):
    global _status
    if not job['result'].exists():
        raise RuntimeError('Transfer stopped. Your animation is unchanged; see the transfer log.')
    answer = json.loads(job['result'].read_text(encoding='utf-8'))
    if answer.get('status') != 'completed':
        raise RuntimeError(answer.get('message', 'Transfer failed'))
    scene = bpy.data.scenes.get(job['scene'])
    rigs = [scene.objects.get(name) if scene else None for name in job.get('rigs', [job['rig']])]
    current = job['current']
    if job['operation'] == 'return':
        if bpy.data.filepath != job['source'] or not all(rigs) or group_fingerprint(scene, rigs) != job['signature']:
            raise RuntimeError('Blender changed during transfer. Return saved on disk; no artist edits replaced.')
        for rig in rigs:
            validate(rig)
        plans = answer.get('actions', [dict(rig=rigs[0].name, action=answer.get('action'), slot=answer.get('slot'))])
        if len(plans) != len(rigs) or {p['rig'] for p in plans} != {rig.name for rig in rigs}:
            raise RuntimeError('Returned characters do not match the sent group. No actions assigned.')
        by_rig = {p['rig']: p for p in plans}
        originals = [(rig, rig.animation_data.action if rig.animation_data else None,
                      rig.animation_data.action_slot if rig.animation_data else None) for rig in rigs]
        fake_states = {old: old.use_fake_user for _, old, _ in originals if old}
        original_pose_defaults = pose_defaults(rigs)
        names = [by_rig[rig.name]['action'] for rig in rigs]
        if len(set(names)) != len(names):
            raise RuntimeError('Returned actions are not unique.')
        with bpy.data.libraries.load(answer['library'], link=False) as (source, target):
            if not set(names).issubset(source.actions):
                raise RuntimeError('Returned action missing from transfer library.')
            target.actions = names
        loaded = list(target.actions)
        candidates = []
        candidate_slots = []
        old_receipt = dict(current)
        try:
            # Validate every slot BEFORE assigning either character.
            for rig, action in zip(rigs, loaded):
                if not action or by_rig[rig.name]['slot'] not in action.slots:
                    raise RuntimeError('Returned action slot is missing. No actions assigned.')
            for (rig, old, old_slot), action in zip(originals, loaded):
                candidate, slot = relative_action(old, old_slot, action, action.slots[by_rig[rig.name]['slot']])
                candidates.append(candidate)
                candidate_slots.append(slot)
            for (rig, old, _), action, slot in zip(originals, candidates, candidate_slots):
                if old:
                    old.use_fake_user = True
                rig.animation_data_create()
                rig.animation_data.action = action
                rig.animation_data.action_slot = slot
            scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
            if current.get('signature_version') != 'pose-v1':
                current['export_signature'] = current['source_signature']
                current['source_signature'] = answer['pose_references']['source']
                current['signature_version'] = 'pose-v1'
            current['applied_signature'] = group_fingerprint(scene, rigs)
            current['applied_export_signature'] = legacy_group_fingerprint(scene, rigs)
            write_json(job['receipt'], current)
        except Exception:
            for rig, old, old_slot in originals:
                rig.animation_data_create()
                rig.animation_data.action = old
                if old_slot:
                    rig.animation_data.action_slot = old_slot
            for old, value in fake_states.items():
                old.use_fake_user = value
            restore_pose_defaults(rigs, original_pose_defaults)
            for action in set(loaded + candidates):
                if action:
                    bpy.data.actions.remove(action)
            scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
            current.clear()
            current.update(old_receipt)
            raise
        for action in loaded:
            if action not in candidates:
                bpy.data.actions.remove(action)
        held = max((p.get('held_frames', 0) for p in plans), default=0)
        held = max(held, answer.get('held_frames', 0))
        _status = (f'Imported. Final pose held for {held} remaining frames. Save Blender normally.' if held else
                   'Imported. Previous action kept. Save Blender normally.')
    else:
        current['audio'] = answer.get('audio')
        write_json(job['receipt'], current)
        _status = 'Ready in Cascadeur. Animate, then click Import Back.'
        music = answer.get('audio')
        if music and music.get('status') == 'ready':
            _status += f' Music aligned at native frame {music["start_frame"]}; {answer["fps"]:g} fps.'
        elif music and music.get('status') in {'not-in-edit', 'outside-edit'}:
            _status += ' This scene has no matching passage in 00_EDIT.'
    invalidate_preview()
    return answer


def poll_transfer():
    global _running, _status
    if _running:
        process = _running['process']
        if process.poll() is not None:
            try:
                finish(_running)
            except Exception as exc:
                _status = str(exc).strip().splitlines()[-1]
                print('Animation Roundtrip:', exc)
            _running = None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    refresh_link_previews()
    return 1.0


class ANIMATION_OT_send_cascadeur(bpy.types.Operator):
    bl_idname = 'animation.send_cascadeur'
    bl_label = 'Send to Cascadeur'
    bl_description = 'Back up blocking, prepare the character rig and open Cascadeur'

    def execute(self, context):
        try:
            launch(context, 'send')
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class ANIMATION_OT_import_cascadeur(bpy.types.Operator):
    bl_idname = 'animation.import_cascadeur'
    bl_label = 'Import Back'
    bl_description = 'Save the managed Cascadeur project and import a new Blender action'

    def execute(self, context):
        try:
            launch(context, 'return')
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class ANIMATION_OT_roundtrip_copy_path(bpy.types.Operator):
    bl_idname = 'animation.roundtrip_copy_path'
    bl_label = 'Copy file path'
    bl_description = 'Copy the full linked Cascadeur file path for this selection'
    filepath: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return 'Copy linked file path:\n' + properties.filepath

    def execute(self, context):
        try:
            rigs = characters(context)
            link = inspect_link(group_folder(bpy.data.filepath, context.scene, rigs))
            if not bpy.data.filepath or not link['exists']:
                raise ValueError('No linked Cascadeur file exists for this selection.')
            context.window_manager.clipboard = link['file']
        except (ValueError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class ANIMATION_OT_roundtrip_show_folder(bpy.types.Operator):
    bl_idname = 'animation.roundtrip_show_folder'
    bl_label = 'Show folder'
    bl_description = 'Open the folder of the linked Cascadeur project for this selection'

    def execute(self, context):
        try:
            rigs = characters(context)
            link = inspect_link(group_folder(bpy.data.filepath, context.scene, rigs))
            if not bpy.data.filepath or not link['exists']:
                raise ValueError('No linked Cascadeur file exists for this selection.')
            bpy.ops.wm.path_open(filepath=str(Path(link['file']).parent))
        except (ValueError, OSError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class ANIMATION_PT_roundtrip(bpy.types.Panel):
    bl_label = 'Blender / Cascadeur'
    bl_idname = 'ANIMATION_PT_roundtrip'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Animation'

    def draw(self, context):
        layout = self.layout
        import textwrap
        rigs, preview = [], None
        try:
            rigs = characters(context)
            labels = [rig.name.rsplit('.Control.', 1)[-1].removesuffix('.Rig') for rig in rigs]
            layout.label(text='Characters: ' + ' + '.join(labels))
        except ValueError:
            layout.label(text='Select a character mesh or armature')
        if rigs:
            try:
                preview = link_preview(context, rigs)
            except (ValueError, OSError) as exc:
                preview = {'action': 'blocked', 'label': 'Cannot read link', 'file': None,
                           'exists': False, 'detail': str(exc), 'error': True}
        buttons = layout.column(align=True)
        buttons.enabled = _running is None
        buttons.scale_y = 1.25
        send = buttons.row()
        send.enabled = bool(rigs) and (not preview or preview['action'] != 'blocked')
        send.operator('animation.send_cascadeur', text=preview['label'] if preview else 'Send to Cascadeur',
                      icon='FILE_FOLDER' if preview and preview['action'] == 'open' else 'EXPORT')
        back = buttons.row()
        back.enabled = bool(preview and preview['exists'] and preview['action'] != 'blocked')
        back.operator('animation.import_cascadeur', icon='IMPORT')
        if preview:
            box = layout.box()
            if preview['file']:
                box.label(text='Linked: Animation.casc' if preview['exists'] else 'Linked file missing',
                          icon='CHECKMARK' if preview['exists'] else 'ERROR')
                box.label(text=Path(preview['file']).parent.name)
                if preview['exists']:
                    row = box.row(align=True)
                    row.operator('animation.roundtrip_copy_path', icon='COPYDOWN').filepath = preview['file']
                    row.operator('animation.roundtrip_show_folder', icon='FILE_FOLDER')
            else:
                box.label(text='Cannot read link' if preview.get('error') else 'No linked project yet',
                          icon='ERROR' if preview.get('error') else 'INFO')
            if preview['action'] != 'open':
                for line in textwrap.wrap(preview['detail'], width=38):
                    box.label(text=line)
        scene = context.scene
        start, end = scene.frame_start, scene.frame_end
        layout.label(text=f'Frames: {start} - {end}')
        # Keep status readable in a narrow sidebar.
        if _running or (rigs and _status_scope == selection_scope(bpy.data.filepath, scene, rigs)):
            for line in textwrap.wrap(_status, width=38):
                layout.label(text=line)
        if _running:
            elapsed = int(time.monotonic() - _running['started'])
            layout.label(text=f'Working: {elapsed // 60}m {elapsed % 60:02d}s')


classes = (ANIMATION_OT_send_cascadeur, ANIMATION_OT_import_cascadeur,
           ANIMATION_OT_roundtrip_copy_path, ANIMATION_OT_roundtrip_show_folder, ANIMATION_PT_roundtrip)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.app.timers.register(poll_transfer, persistent=True)
    bpy.app.handlers.depsgraph_update_post.append(invalidate_preview)
    bpy.app.handlers.load_post.append(invalidate_preview)


def unregister():
    if bpy.app.timers.is_registered(poll_transfer):
        bpy.app.timers.unregister(poll_transfer)
    for handlers in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if invalidate_preview in handlers:
            handlers.remove(invalidate_preview)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
