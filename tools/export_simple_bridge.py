"""Isolated Simple Blender -> GLB + shot tracks + master-edit manifest.

Never saves a blend file. Content-addressed assets are published before the
atomic project.json update, so an interrupted push preserves the last preview.
"""
import argparse
import hashlib
import json
import math
import os
import struct
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simple_blender_tools as helpers

VERSION = 'simple-blender-bridge/1.5'
CONVERT = Matrix.Rotation(-math.pi / 2, 4, 'X')


def flat(matrix):
    return [round(float(v), 8) for row in matrix.transposed() for v in row]


def atomic_json(path, value):
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(value, separators=(',', ':'), allow_nan=False))
    os.replace(temp, path)


def inputs(modifier):
    result = {}
    for socket in modifier.node_group.interface.items_tree:
        if socket.item_type == 'SOCKET' and socket.in_out == 'INPUT' and socket.socket_type != 'NodeSocketGeometry':
            result[socket.name] = getattr(modifier.properties.inputs, socket.identifier)
    return result


def source_role(obj):
    while obj is not None:
        if 'custom_paint_layer' in obj:
            role = int(obj['custom_paint_layer'])
            if not 1 <= role <= 4:
                raise ValueError('Paint role must be Background=1, Red=2, Black/Crowd=3 or Shadow=4')
            return role
        obj = obj.parent
    return 1


def material_state(material):
    bsdf = next((n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if material.use_nodes else None
    return {'name': material.name, 'color': list(bsdf.inputs['Base Color'].default_value) if bsdf else list(material.diffuse_color), 'roughness': float(bsdf.inputs['Roughness'].default_value) if bsdf else material.roughness, 'metalness': float(bsdf.inputs['Metallic'].default_value) if bsdf else material.metallic}


def visible_objects(scene):
    allowed = set()
    def visit(collection, hidden=False):
        hidden = hidden or collection.hide_render
        if not hidden:
            for obj in collection.objects:
                ad=obj.animation_data
                curves=[f for layer in ad.action.layers for strip in layer.strips for bag in strip.channelbags for f in bag.fcurves] if ad and ad.action else []
                animated=any(f.data_path=='hide_render' for f in curves) or bool(ad and any(f.data_path=='hide_render' for f in ad.drivers))
                if not obj.hide_render or animated:
                    allowed.add(obj)
            for child in collection.children:
                visit(child, hidden)
    visit(scene.collection)
    # Excluded layer collections are absent from the evaluated graph and cannot
    # be selected for glTF. Respect the active shot's authored layer exclusions.
    return sorted((o for o in allowed if o.name in bpy.context.view_layer.objects), key=lambda o: o.name)


def geometry_digest(objects, dg, digest):
    """Include evaluated geometry, UVs, weights and material graphs in the key."""
    for obj in objects:
        digest.update(obj.name.encode())
        digest.update(str(source_role(obj)).encode())
        if obj.type != 'MESH':
            continue
        evaluated = obj.evaluated_get(dg)
        mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
        try:
            for items, field, size, dtype in [(mesh.vertices, 'co', 3, np.float32), (mesh.loops, 'vertex_index', 1, np.int32), (mesh.polygons, 'loop_total', 1, np.int32), (mesh.polygons, 'material_index', 1, np.int32)]:
                data = np.empty(len(items) * size, dtype=dtype)
                items.foreach_get(field, data)
                digest.update(data.tobytes())
            for uv in mesh.uv_layers:
                data = np.empty(len(uv.data) * 2, dtype=np.float32)
                uv.data.foreach_get('uv', data)
                digest.update(data.tobytes())
            digest.update(str([(g.name, g.index) for g in obj.vertex_groups]).encode())
            digest.update(str([[(g.group, round(g.weight, 8)) for g in v.groups] for v in obj.data.vertices]).encode())
            for slot in obj.material_slots:
                if slot.material:
                    material = slot.material
                    graph = [(n.bl_idname, n.name, [(i.name, str(i.default_value)) for i in n.inputs if hasattr(i, 'default_value')]) for n in material.node_tree.nodes] if material.use_nodes else []
                    links = [(l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in material.node_tree.links] if material.use_nodes else []
                    digest.update(json.dumps([material_state(material), graph, links], sort_keys=True).encode())
                    if material.use_nodes:
                        for node in material.node_tree.nodes:
                            if node.type == 'TEX_IMAGE' and node.image:
                                image = node.image
                                digest.update(image.name.encode())
                                if image.packed_file:
                                    digest.update(image.packed_file.data)
                                elif image.filepath:
                                    path = Path(bpy.path.abspath(image.filepath))
                                    if path.is_file():
                                        digest.update(hashlib.sha256(path.read_bytes()).digest())
        finally:
            evaluated.to_mesh_clear()


def prepare_crowd(scene, scatter):
    original = next(m for m in scatter.modifiers if m.type == 'NODES')
    settings = inputs(original)
    prototype = settings['Character Source'].value
    if not prototype:
        raise ValueError('Crowd Character Source is missing: ' + scatter.name)
    pick = settings.get('Pick Character')
    variants = [list(prototype.all_objects)]
    if pick and pick.value:
        if prototype.children or any(o.type != 'MESH' for o in prototype.objects):
            raise ValueError('Picked crowd variants must be direct mesh children: ' + prototype.name)
        variants = [[o] for o in sorted(prototype.objects, key=lambda o: o.name)]
        if not variants:
            raise ValueError('Crowd has no character variants: ' + prototype.name)
    probe = scatter.copy()
    probe.name = '_Bridge.CrowdPointProbe'
    probe.animation_data_clear()
    scene.collection.objects.link(probe)
    probe.hide_render = True
    inputs(next(m for m in probe.modifiers if m.type == 'NODES'))['Points Only'].value = True
    # Sample the native placement points, not half a million realized vertices
    # on every frame. Keep the host object in the graph for its animation.
    original.show_viewport = False
    original.show_render = False
    return {'scatter': scatter, 'probe': probe, 'prototype': prototype, 'variants': variants, 'frames': [], 'ids': set(), 'agent_variants': {}}


def sample_crowd(crowd, frame, dg):
    source = crowd['scatter']
    source_settings = inputs(next(m for m in source.modifiers if m.type == 'NODES'))
    probe_settings = inputs(next(m for m in crowd['probe'].modifiers if m.type == 'NODES'))
    for name, setting in source_settings.items():
        if name != 'Points Only' and probe_settings[name].value != setting.value:
            probe_settings[name].value = setting.value
    crowd['probe'].update_tag()
    bpy.context.view_layer.update()
    evaluated = crowd['probe'].evaluated_get(dg)
    mesh = evaluated.to_mesh()
    agents = []
    try:
        def read(name, index):
            item = mesh.attributes[name].data[index]
            return item.vector[:] if hasattr(item, 'vector') else item.value
        for index in range(len(mesh.vertices)):
            agent_id = int(read('cfl_agent_id', index))
            variant = int(read('cfl_agent_variant', index)) if len(crowd['variants']) > 1 else 0
            if not 0 <= variant < len(crowd['variants']):
                raise ValueError('Crowd variant index is out of range')
            # Distinct roots also support animated seed changes: existing
            # placement visibility hides the unselected type for that frame.
            agent_id = agent_id * len(crowd['variants']) + variant
            crowd['agent_variants'][agent_id] = variant
            matrix = CONVERT @ source.evaluated_get(dg).matrix_world @ Matrix.Translation(read('cfl_agent_origin', index)) @ Euler(read('cfl_agent_rotation', index), 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((float(read('cfl_agent_scale', index)),) * 3 + (1,)) @ CONVERT.inverted()
            position, rotation, scale = matrix.decompose()
            agents.append({'id': agent_id, 'position': list(position), 'rotation': list(rotation)[1:] + [rotation.w], 'scale': list(scale)})
            crowd['ids'].add(agent_id)
    finally:
        evaluated.to_mesh_clear()
    crowd['frames'].append({'frame': frame, 'agents': agents})


def merge_animations(path, name):
    blob = path.read_bytes()
    length = struct.unpack_from('<I', blob, 12)[0]
    document = json.loads(blob[20:20 + length])
    merged = {'name': name, 'channels': [], 'samplers': []}
    targets = set()
    for clip in document.get('animations', []):
        offset = len(merged['samplers'])
        merged['samplers'].extend(clip['samplers'])
        for channel in clip['channels']:
            key = (channel['target'].get('node'), channel['target'].get('path'))
            if key in targets:
                raise ValueError('Conflicting scene animation channel: ' + str(key))
            targets.add(key)
            merged['channels'].append({**channel, 'sampler': channel['sampler'] + offset})
    if merged['channels']:
        document['animations'] = [merged]
    encoded = json.dumps(document, separators=(',', ':')).encode()
    encoded += b' ' * (-len(encoded) % 4)
    remainder = blob[20 + length:]
    path.write_bytes(struct.pack('<III', 0x46546C67, 2, 20 + len(encoded) + len(remainder)) + struct.pack('<II', len(encoded), 0x4E4F534A) + encoded + remainder)


def export_shot(scene, out, previous):
    started = time.monotonic()
    bpy.context.window.scene = scene
    scene.frame_set(scene.frame_start)
    bpy.context.view_layer.update()
    if not scene.camera:
        raise ValueError(scene.name + ' needs an active camera')
    sid = scene.get('sb_shot_id', scene.name.split('_')[0])
    if not isinstance(sid, str) or not sid.replace('_', '').isalnum():
        raise ValueError('Shot ID must contain only letters, numbers and underscores')
    objects = visible_objects(scene)
    for obj in objects:
        if obj.type == 'LIGHT' and obj.data.type not in {'SUN','POINT','SPOT'}:
            raise ValueError('Use Sun, Point or Spot lights for the bridge. Unsupported light: '+obj.name)
    crowds = [prepare_crowd(scene, o) for o in objects if o.get('sb_source_id') == 'crowd.scatter']
    scatter_objects = {c['scatter'] for c in crowds}
    dg = bpy.context.evaluated_depsgraph_get()
    digest = hashlib.sha256(VERSION.encode())
    geometry_digest([o for o in objects if o not in scatter_objects], dg, digest)
    for crowd in crowds:
        geometry_digest(list(crowd['prototype'].all_objects), dg, digest)
        digest.update(str(list(crowd['prototype'].instance_offset)).encode())
        for obj in crowd['prototype'].all_objects:
            digest.update(str(flat(obj.matrix_world)).encode())
    materials = sorted({m for o in objects if o.type == 'MESH' for m in o.data.materials if m}, key=lambda m: m.name)
    # Object material overrides are authoritative for the two identities.
    materials = sorted(set(materials) | {s.material for o in objects if o.type == 'MESH' for s in o.material_slots if s.material}, key=lambda m: m.name)
    tracks = []
    static = True
    for material in materials:
        if material.animation_data or (material.use_nodes and material.node_tree.animation_data):
            static = False
    if scene.world and (scene.world.animation_data or (scene.world.use_nodes and scene.world.node_tree.animation_data)):
        static = False
    for obj in objects:
        ad = obj.animation_data
        if ad and (ad.drivers or ad.nla_tracks):
            static = False
        if ad and ad.action:
            curves = [f for layer in ad.action.layers for strip in layer.strips for bag in strip.channelbags for f in bag.fcurves]
            if any(f.modifiers or any(abs(p.co.y-f.keyframe_points[0].co.y)>1e-7 for p in f.keyframe_points) for f in curves):
                static = False
        if obj.type == 'MESH' and obj.data.shape_keys and obj.data.shape_keys.animation_data:
            static = False
        if obj.type in {'CAMERA','LIGHT'} and obj.data.animation_data:
            static = False
    for crowd in crowds:
        controls = inputs(next(m for m in crowd['scatter'].modifiers if m.type == 'NODES'))
        if 'Enable Motion' in controls and controls['Enable Motion'].value:
            static = False
    for frame in range(scene.frame_start, scene.frame_end + 1):
        if static and tracks:
            tracks.append({**tracks[0], 'frame': frame})
            for crowd in crowds:
                crowd['frames'].append({'frame': frame, 'agents': crowd['frames'][0]['agents']})
            continue
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        camera = scene.camera.evaluated_get(dg)
        lights = [{'node': o.name, 'type': o.data.type, 'color': list(o.data.color), 'energy': float(o.data.energy), 'matrixWorld': flat(CONVERT @ o.evaluated_get(dg).matrix_world), 'size': float(getattr(o.data, 'size', 1)), 'spotSize': float(getattr(o.data, 'spot_size', math.pi / 4)), 'spotBlend': float(getattr(o.data, 'spot_blend', 0.15))} for o in objects if o.type == 'LIGHT']
        tracks.append({'frame': frame, 'camera': {'matrixWorld': flat(CONVERT @ camera.matrix_world), 'projection': flat(scene.camera.calc_matrix_camera(dg, x=scene.render.resolution_x, y=scene.render.resolution_y)), 'near': scene.camera.data.clip_start, 'far': scene.camera.data.clip_end}, 'lights': lights, 'materials': [material_state(m) for m in materials], 'hidden': [o.name for o in objects if o.hide_render]})
        for obj in objects:
            digest.update(np.asarray(obj.evaluated_get(dg).matrix_world, dtype=np.float32).tobytes())
            if obj.type == 'ARMATURE':
                for bone in obj.evaluated_get(dg).pose.bones:
                    digest.update(np.asarray(bone.matrix, dtype=np.float32).tobytes())
            if obj.type == 'MESH' and obj.data.shape_keys:
                digest.update(str([k.value for k in obj.data.shape_keys.key_blocks]).encode())
        for crowd in crowds:
            sample_crowd(crowd, frame, dg)
        if (frame-scene.frame_start) % 24 == 0:
            print('BRIDGE_SAMPLE', sid, frame, flush=True)
    fps = scene.render.fps / scene.render.fps_base
    background = [0.75, 0.75, 0.75]
    strength = 0.35
    if scene.world and scene.world.use_nodes:
        bg = next((n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND'), None)
        if bg:
            background = list(bg.inputs['Color'].default_value)[:3]
            strength = float(bg.inputs['Strength'].default_value)
    content = {'id': sid, 'label': scene.name, 'fps': fps, 'frameRange': [scene.frame_start, scene.frame_end], 'resolution': [round(scene.render.resolution_x * scene.render.resolution_percentage / 100), round(scene.render.resolution_y * scene.render.resolution_percentage / 100)], 'tracks': tracks, 'world': {'color': background, 'strength': strength}, 'crowds': [{'prefix': c['scatter'].name + '.Agent.', 'frames': c['frames']} for c in crowds]}
    digest.update(json.dumps(content, sort_keys=True).encode())
    revision = digest.hexdigest()[:24]
    relative = f'shots/{sid}-{revision}'
    record = {'id': sid, 'label': scene.name, 'fps': fps, 'frameRange': content['frameRange'], 'resolution': content['resolution'], 'revision': revision, 'scene': relative + '.glb', 'metadata': relative + '.json'}
    if previous and previous.get('revision') == revision and (out / record['scene']).exists() and (out / record['metadata']).exists():
        for crowd in crowds:
            bpy.data.objects.remove(crowd['probe'], do_unlink=True)
        print('BRIDGE_SHOT_UNCHANGED', sid, round(time.monotonic()-started, 2), flush=True)
        return record
    scene.frame_set(scene.frame_start)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    selected = set(objects) - scatter_objects
    for crowd in crowds:
        prototype = crowd['prototype']
        for original in prototype.all_objects:
            if original.type != 'MESH':
                continue
            evaluated = original.evaluated_get(dg)
            mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=dg)
            mesh.transform(Matrix.Translation(-prototype.instance_offset) @ original.matrix_world)
            for index, slot in enumerate(original.material_slots):
                if slot.material and index < len(mesh.materials):
                    mesh.materials[index] = slot.material
            first = {a['id']: a for a in crowd['frames'][0]['agents']}
            for agent_id in sorted(crowd['ids']):
                if original not in crowd['variants'][crowd['agent_variants'][agent_id]]:
                    continue
                root_name = crowd['scatter'].name + '.Agent.' + str(agent_id)
                root = bpy.data.objects.get(root_name)
                if root is None:
                    root = bpy.data.objects.new(root_name, None)
                    scene.collection.objects.link(root)
                    agent = first.get(agent_id)
                    if agent:
                        root.rotation_mode = 'QUATERNION'
                        root.location = CONVERT.inverted() @ Vector(agent['position'])
                        # Root matrices are authored in Blender axes for glTF.
                        matrix = Matrix.LocRotScale(Vector(agent['position']), __import__('mathutils').Quaternion((agent['rotation'][3], *agent['rotation'][:3])), Vector(agent['scale']))
                        root.matrix_world = CONVERT.inverted() @ matrix @ CONVERT
                    selected.add(root)
                obj = bpy.data.objects.new(root_name + '.' + original.name, mesh)
                obj.parent = root
                obj['custom_paint_layer'] = 3
                scene.collection.objects.link(obj)
                selected.add(obj)
        bpy.data.objects.remove(crowd['probe'], do_unlink=True)
    # Exclude helper pointers and source asset metadata from glTF extras.
    roles = {obj: source_role(obj) for obj in selected}
    for obj in selected:
        role = roles[obj]
        for key in list(obj.keys()):
            del obj[key]
        if obj.type == 'MESH':
            obj['custom_paint_layer'] = role
        obj['bridge_name'] = obj.name
    for obj in scene.objects:
        obj.select_set(obj in selected)
    bpy.context.view_layer.objects.active = scene.camera
    bpy.context.view_layer.update()
    path = out / record['scene']
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True, use_active_scene=True, export_cameras=True, export_lights=True, export_animations=not static, export_rest_position_armature=False, export_animation_mode='SCENE', export_frame_range=True, export_force_sampling=True, export_anim_slide_to_zero=True, export_extras=True, export_yup=True, export_apply=False)
    merge_animations(path, sid)
    atomic_json(out / record['metadata'], content)
    print('BRIDGE_SHOT_EXPORTED', sid, path.stat().st_size, round(time.monotonic()-started, 2), flush=True)
    return record


def master_edit(scene, shots, out):
    editor = scene.sequence_editor
    clips, audio = [], []
    fps = scene.render.fps / scene.render.fps_base
    by_scene = {s.name: s.get('sb_shot_id', s.name.split('_')[0]) for s in bpy.data.scenes if s.get('sb_shot')}
    for strip in editor.strips if editor else []:
        if strip.mute:
            continue
        if strip.type == 'SCENE':
            if strip.scene.name not in by_scene:
                raise ValueError('Master Scene Strips must reference SH shot scenes: ' + strip.name)
            if strip.scene_input != 'CAMERA':
                raise ValueError('Use Camera input for Scene Strip: ' + strip.name)
            if strip.use_reverse_frames or getattr(strip, 'speed_factor', 1) != 1:
                raise ValueError('Bake retiming into the shot before pushing: ' + strip.name)
            sid = by_scene[strip.scene.name]
            shot = next(s for s in shots if s['id'] == sid)
            if abs(shot['fps'] - fps) > 1e-6:
                raise ValueError('All shots and 00_EDIT must share the same frame rate')
            start, end = int(strip.frame_final_start), int(strip.frame_final_end)
            source_start=int(strip.scene.frame_start + start - strip.frame_start)
            if source_start<shot['frameRange'][0] or source_start+end-start-1>shot['frameRange'][1]:
                raise ValueError('Strip exceeds the exported shot range; use Update Scene Frame Range: '+strip.name)
            if abs(strip.blend_alpha-1)>1e-6:
                raise ValueError('Only full-opacity Scene Strips are supported: '+strip.name)
            clips.append({'id': strip.name, 'shot': sid, 'start': start, 'end': end, 'sourceStart': source_start, 'channel': strip.channel, 'opacity': float(strip.blend_alpha), 'blend': strip.blend_type})
        elif strip.type == 'SOUND':
            import shutil
            source = Path(bpy.path.abspath(strip.sound.filepath))
            if not source.is_file():
                raise ValueError('Soundtrack file is missing: ' + str(source))
            digest = hashlib.sha256(source.read_bytes()).hexdigest()[:24]
            rel = 'audio/' + digest + source.suffix.lower()
            (out / 'audio').mkdir(exist_ok=True)
            if not (out / rel).exists():
                shutil.copy2(source, out / rel)
            audio.append({'id': strip.name, 'asset': rel, 'start': int(strip.frame_final_start), 'end': int(strip.frame_final_end), 'sourceStart': float(strip.frame_offset_start) / fps, 'volume': float(strip.volume)})
        elif strip.type in {'GAMMA_CROSS', 'CROSS'}:
            raise ValueError('Dissolve effects are not exported yet; use hard cuts for now: ' + strip.name)
        else:
            raise ValueError('Unsupported master strip: ' + strip.type + ' (' + strip.name + ')')
    return {'fps': fps, 'frameRange': [scene.frame_start, scene.frame_end], 'resolution': [scene.render.resolution_x, scene.render.resolution_y], 'clips': clips, 'audio': audio}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--mode', choices=['ALL', 'EDIT'], default='ALL')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    source, out = Path(args.source).resolve(), Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    lock = out / '.export.lock'
    if lock.exists():
        try:
            pid = json.loads(lock.read_text())['pid']
            os.kill(pid, 0)
        except (ProcessLookupError, ValueError, KeyError):
            lock.unlink(missing_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise RuntimeError('Another push is already exporting this project')
    with os.fdopen(fd, 'w') as stream:
        json.dump({'pid': os.getpid()}, stream)
    import atexit
    atexit.register(lambda: lock.unlink(missing_ok=True))
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    if helpers.EDIT_SCENE not in bpy.data.scenes:
        raise ValueError('Open a Simple Blender authoring file with 00_EDIT')
    old = json.loads((out / 'project.json').read_text()) if (out / 'project.json').exists() else {'shots': []}
    if args.mode == 'EDIT' and not old['shots']:
        raise ValueError('Push all shots once before pushing only the edit')
    if args.mode == 'ALL':
        helpers.sync_instances()
        shot_scenes = sorted([s for s in bpy.data.scenes if s.get('sb_shot')], key=lambda s: s.name)
        shots = [export_shot(s, out, next((x for x in old['shots'] if x['id'] == s.get('sb_shot_id')), None)) for s in shot_scenes]
    else:
        shots = old['shots']
    edit = master_edit(bpy.data.scenes[helpers.EDIT_SCENE], shots, out)
    project = {'schema': 'simple-blender-project/1', 'exporter': VERSION, 'label': 'Simple Blender · Red', 'shots': shots, 'edit': edit}
    project['revision'] = hashlib.sha256(json.dumps(project, sort_keys=True).encode()).hexdigest()[:24]
    atomic_json(out / 'project.json', project)
    if hashlib.sha256(source.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError('Source blend changed during export')
    print('BRIDGE_READY', project['revision'], flush=True)


if __name__ == '__main__':
    main()
