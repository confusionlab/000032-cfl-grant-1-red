"""Read-only camera cut discovery; no persistent IDs are written into Blender.

Constant interpolation belongs to the LEFT key. The cut is at the next key,
not at the beginning of the held interval. Anchors exclude keyframe timing so
moving a key preserves its style association on the next source export.
"""
import hashlib
import json
import math
from collections import defaultdict


def token(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()[:20]


def constant_steps(points):
    counts = defaultdict(int)
    keys = []
    for point in points:
        value = float(point['value'])
        signature = format(value, '.12g')
        occurrence = counts[signature]
        counts[signature] += 1
        keys.append({**point, 'keyToken': token([signature, occurrence]), 'duplicateValue': occurrence > 0})
    return [right for left, right in zip(keys, keys[1:])
            if left['interpolation'] == 'CONSTANT'
            and not math.isclose(float(left['value']), float(right['value']), rel_tol=1e-7, abs_tol=1e-7)]


def build_segments(scene_name, start, end, initial_camera, markers, jumps):
    markers = sorted(markers, key=lambda m: (m['frame'], m['anchorId']))

    def active(frame):
        # Blender uses the earliest bound camera before its first camera marker.
        return next((m['camera'] for m in reversed(markers) if m['frame'] <= frame), markers[0]['camera'] if markers else initial_camera)

    events = defaultdict(list)
    for marker in markers:
        if start <= marker['frame'] <= end:
            events[math.ceil(marker['frame'])].append({**marker, 'kind': 'camera-marker'})
    for jump in jumps:
        if start <= jump['frame'] <= end and active(jump['frame']) == jump['camera']:
            events[math.ceil(jump['frame'])].append({**jump, 'kind': 'constant-keyframe'})
    events[start].append({'kind': 'scene-start', 'camera': active(start), 'frame': start,
                          'anchorId': token([scene_name, 'scene-start'])})
    cuts = sorted(events)
    result = []
    for i, frame in enumerate(cuts):
        anchors = sorted(events[frame], key=lambda a: ({'camera-marker': 0, 'constant-keyframe': 1, 'scene-start': 2}[a['kind']], a['anchorId']))
        primary = anchors[0]
        mark_id = 'mark-' + token([scene_name, active(frame), primary['anchorId']])
        result.append({'markId': mark_id, 'anchorIds': [a['anchorId'] for a in anchors],
                       'camera': active(frame), 'frame': frame,
                       'frameRange': [frame, cuts[i + 1] - 1 if i + 1 < len(cuts) else end],
                       'interpolation': 'CONSTANT', 'anchors': anchors})
    return result


def action_curves(action, slot):
    legacy = getattr(action, 'fcurves', None)
    if legacy is not None:
        for curve in legacy:
            yield 'legacy', curve
    elif slot:
        for layer in action.layers:
            for strip_index, strip in enumerate(layer.strips):
                if hasattr(strip, 'channelbag'):
                    bag = strip.channelbag(slot)
                    if bag:
                        for curve in bag.fcurves:
                            yield [slot.identifier, layer.name, strip_index], curve


def animated_curves(owner):
    animation = owner.animation_data
    if not animation:
        return
    if animation.action and getattr(animation, 'action_influence', 1) > 0:
        for channel, curve in action_curves(animation.action, getattr(animation, 'action_slot', None)):
            yield ['action', animation.action.name, channel], curve, lambda f: [(f, 0)]
    if not animation.use_nla:
        return
    solo = any(t.is_solo for t in animation.nla_tracks)
    for track in animation.nla_tracks:
        if track.mute or (solo and not track.is_solo):
            continue
        for strip in track.strips:
            if strip.mute or strip.type != 'CLIP' or not strip.action:
                continue
            if strip.use_animated_time:
                raise ValueError(f'Camera NLA animated strip time needs baking: {owner.name}/{strip.name}')

            def mapped(frame, strip=strip):
                duration = strip.action_frame_end - strip.action_frame_start
                if duration <= 0 or not strip.action_frame_start <= frame <= strip.action_frame_end:
                    return []
                if strip.use_reverse:
                    raise ValueError(f'Reversed camera NLA needs baking: {owner.name}/{strip.name}')
                return [(float(strip.frame_start + (frame - strip.action_frame_start + cycle * duration) * strip.scale), cycle)
                        for cycle in range(math.ceil(strip.repeat))
                        if strip.frame_start <= strip.frame_start + (frame - strip.action_frame_start + cycle * duration) * strip.scale <= strip.frame_end]

            for channel, curve in action_curves(strip.action, getattr(strip, 'action_slot', None)):
                yield ['nla', track.name, strip.name, strip.action.name, channel], curve, mapped


def camera_owners(camera):
    owners, seen = [], set()

    def add(owner):
        if owner is None or owner.as_pointer() in seen:
            return
        seen.add(owner.as_pointer())
        owners.append(owner)
        add(getattr(owner, 'parent', None))
        for constraint in getattr(owner, 'constraints', []):
            if not constraint.mute:
                add(getattr(constraint, 'target', None))
                add(getattr(constraint, 'pole_target', None))
        animation = getattr(owner, 'animation_data', None)
        if animation:
            for driver in animation.drivers:
                for variable in driver.driver.variables:
                    for target in variable.targets:
                        target_id = getattr(target, 'id', None)
                        if target_id is not None and hasattr(target_id, 'animation_data'):
                            add(target_id)

    add(camera)
    add(camera.data)
    return owners


def equivalent_configuration(a, b):
    """Compare content rather than a rounded hash (including bin boundaries)."""
    if not a or not b or any(a.get(k) != b.get(k) for k in ('schema', 'scene', 'cameraName')):
        return False
    left, right = a.get('fields', {}), b.get('fields', {})
    if left.keys() != right.keys():
        return False
    return all(math.isclose(value, right[key], rel_tol=1e-5, abs_tol=1e-4)
               if type(value) in (int, float) and type(right[key]) in (int, float)
               else type(value) is type(right[key]) and value == right[key] for key, value in left.items())


def match_configuration_preset(mark, presets):
    config = mark.get('configuration')
    matches = [p for p in presets if equivalent_configuration(config, p.get('configuration'))] if config else []
    if not matches:
        # Old banks can migrate by their original source anchor. A known changed
        # configuration must never inherit a previous pose's style via its key.
        candidates = [p for p in presets if not config or not p.get('configuration')]
        matches = [p for p in candidates if p.get('markId') == mark['markId']]
        if not matches:
            matches = [p for p in candidates if set(p.get('anchorIds', [])) & set(mark['anchorIds'])]
    if len(matches) > 1 and (not config or any(not p.get('configuration') or p['settings'] != matches[0]['settings'] for p in matches)):
        raise ValueError('Conflicting saved styles for the same camera configuration.')
    return matches[0] if matches else None


def camera_configuration(scene, camera, frame):
    """Authored static/held state, excluding time, smooth movement and shake.

    Use local controller state, not an evaluated world matrix at the sample
    time: the latter changes whenever a moving camera's cut is retimed.
    Controller/action names and key indices are deliberately absent.
    """
    from mathutils import Euler, Quaternion, Vector, Matrix
    fields = {'aspect': scene.render.resolution_x * scene.render.pixel_aspect_x /
              (scene.render.resolution_y * scene.render.pixel_aspect_y)}
    for index, owner in enumerate(camera_owners(camera)):
        channels = defaultdict(list)
        for _, curve, mapped in animated_curves(owner):
            if curve.mute or not curve.keyframe_points:
                continue
            points = [{'frame': float(k.co.x), 'value': float(k.co.y), 'interpolation': k.interpolation}
                      for k in curve.keyframe_points]
            steps = constant_steps(points)
            if steps or all(math.isclose(p['value'], points[0]['value'], abs_tol=1e-7) for p in points):
                events = [(f, step['value']) for step in steps for f, _ in mapped(step['frame'])]
                preceding = sorted((f, v) for f, v in events if f <= frame)
                value = preceding[-1][1] if preceding else points[0]['value']
            else:
                value = None  # continuous motion is not a new configuration
            channels[(curve.data_path, curve.array_index)].append(value)
        drivers = {d.data_path for d in owner.animation_data.drivers} if owner.animation_data else set()
        prefix = str(index) + ':'

        def value(path, axis=0, default=None):
            if path in drivers:
                fields[prefix + 'motion:' + path + ':' + str(axis)] = True
                return default
            values = channels.get((path, axis))
            if values:
                if None in values:
                    fields[prefix + 'motion:' + path + ':' + str(axis)] = True
                    return default
                if len(values) > 1:
                    raise ValueError('Layered held camera channels need baking: ' + owner.name + '/' + path)
                return values[0]
            raw = owner.path_resolve(path)
            return raw[axis] if hasattr(raw, '__len__') and not isinstance(raw, str) else raw

        if hasattr(owner, 'location'):
            location = Vector([value('location', i, 0.0) + value('delta_location', i, 0.0) for i in range(3)])
            scale = Vector([value('scale', i, 1.0) * value('delta_scale', i, 1.0) for i in range(3)])
            if owner.rotation_mode == 'QUATERNION':
                rotation = Quaternion([value('rotation_quaternion', i, 1.0 if i == 0 else 0.0) for i in range(4)])
            elif owner.rotation_mode == 'AXIS_ANGLE':
                aa = [value('rotation_axis_angle', i, 1.0 if i == 2 else 0.0) for i in range(4)]
                rotation = Quaternion(Vector(aa[1:]), aa[0])
            else:
                rotation = Euler([value('rotation_euler', i, 0.0) for i in range(3)], owner.rotation_mode).to_quaternion()
            delta = (Quaternion([value('delta_rotation_quaternion', i, 1.0 if i == 0 else 0.0) for i in range(4)])
                     if owner.rotation_mode == 'QUATERNION' else
                     Euler([value('delta_rotation_euler', i, 0.0) for i in range(3)]).to_quaternion())
            rotation.normalize()
            matrix = owner.matrix_parent_inverse @ Matrix.LocRotScale(location, rotation @ delta, scale)
            for i, v in enumerate(v for row in matrix for v in row):
                fields[prefix + 'transform:' + str(i)] = float(v)
            for ci, constraint in enumerate(owner.constraints):
                if constraint.mute:
                    continue
                for prop in ('type', 'influence', 'owner_space', 'target_space', 'track_axis', 'up_axis', 'forward_axis',
                             'use_curve_follow', 'use_fixed_location', 'use_offset', 'mix_mode', 'subtarget', 'head_tail',
                             'distance', 'offset', 'offset_factor'):
                    if hasattr(constraint, prop):
                        fields[prefix + 'constraint:' + str(ci) + ':' + prop] = value(constraint.path_from_id(prop), default=0.0)
                if hasattr(constraint, 'inverse_matrix'):
                    for i, v in enumerate(v for row in constraint.inverse_matrix for v in row):
                        fields[prefix + 'constraint:' + str(ci) + ':inverse:' + str(i)] = float(v)
        if owner == camera.data:
            for prop in ('type', 'lens', 'ortho_scale', 'sensor_fit', 'sensor_width', 'sensor_height',
                         'shift_x', 'shift_y', 'clip_start', 'clip_end', 'dof.use_dof',
                         'dof.focus_distance', 'dof.aperture_fstop', 'dof.aperture_blades',
                         'dof.aperture_rotation', 'dof.aperture_ratio'):
                fields[prefix + prop] = value(prop, default=0.0)
        # Held custom properties and constraint/controller channels also affect
        # driven camera configurations. Smooth bone/target animation is ignored.
        for (path, axis), values in channels.items():
            if not path.startswith(('location', 'rotation_', 'scale', 'delta_')) and None not in values:
                fields[prefix + path + ':' + str(axis)] = value(path, axis, 0.0)
    return {'schema': 'camera-configuration/1', 'scene': scene.name, 'cameraName': camera.name, 'fields': fields}


def identify_configurations(scene, marks):
    known = []
    for mark in marks:
        config = camera_configuration(scene, scene.objects[mark['camera']], mark['frame'])
        previous = next((m for m in known if equivalent_configuration(config, m['configuration'])), None)
        rounded = {**config, 'fields': {k: round(v, 4) if type(v) is float else v for k, v in config['fields'].items()}}
        mark['cameraId'] = previous['cameraId'] if previous else 'camera-' + token(rounded)
        mark['configuration'] = config
        known.append(mark)
    return marks


def _discover_scene_marks(scene, depsgraph):
    """Must run in an isolated Blender process: evaluates subframes, never saves."""
    import numpy as np
    initial = scene.camera.name
    cameras = [o for o in scene.objects if o.type == 'CAMERA']
    marker_counts = defaultdict(int)
    markers = []
    for marker in sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame):
        signature = (marker.name, marker.camera.name)
        occurrence = marker_counts[signature]
        marker_counts[signature] += 1
        markers.append({'name': marker.name, 'frame': marker.frame, 'camera': marker.camera.name,
                        'anchorId': token(['marker', scene.name, *signature, occurrence])})
    jumps = []
    for camera in cameras:
        candidates = defaultdict(list)
        for owner in camera_owners(camera):
            for action_id, curve, mapped in animated_curves(owner):
                if curve.mute:
                    continue
                points = [{'frame': float(k.co.x), 'value': float(k.co.y), 'interpolation': k.interpolation} for k in curve.keyframe_points]
                for step in constant_steps(points):
                    for scene_frame, cycle in mapped(step['frame']):
                        if not scene.frame_start <= scene_frame <= scene.frame_end:
                            continue
                        anchor = {'frame': scene_frame, 'sourceFrame': step['frame'], 'camera': camera.name,
                                  'owner': owner.name, 'action': action_id, 'path': curve.data_path,
                                  'axis': curve.array_index, 'keyToken': step['keyToken'],
                                  'duplicateValue': step['duplicateValue']}
                        anchor['anchorId'] = token([scene.name, camera.name, owner.name, action_id,
                                                    curve.data_path, curve.array_index, step['keyToken'], cycle])
                        candidates[scene_frame].append(anchor)

        def signature(frame):
            whole = math.floor(frame)
            scene.frame_set(whole, subframe=frame - whole)
            evaluated = camera.evaluated_get(depsgraph)
            projection = evaluated.calc_matrix_camera(depsgraph, x=scene.render.resolution_x, y=scene.render.resolution_y)
            return np.concatenate([np.array(evaluated.matrix_world).ravel(), np.array(projection).ravel()])

        for frame, anchors in candidates.items():
            before = signature(frame - .001)
            preceding = signature(frame - .002)
            after = signature(frame)
            # Reject no-op keys, overridden controllers and equivalent rotations.
            if np.max(np.abs(after - before)) > max(1e-5, 10 * np.max(np.abs(before - preceding))):
                jumps.extend(anchors)
    return identify_configurations(scene, build_segments(scene.name, scene.frame_start, scene.frame_end, initial, markers, jumps))


def discover_scene_marks(scene, depsgraph):
    """Restore evaluation state, including a camera changed by bound markers."""
    frame, subframe, camera = scene.frame_current, scene.frame_subframe, scene.camera
    try:
        return _discover_scene_marks(scene, depsgraph)
    finally:
        scene.frame_set(frame, subframe=subframe)
        scene.camera = camera
