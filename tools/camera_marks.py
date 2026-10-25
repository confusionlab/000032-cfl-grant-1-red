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
    return build_segments(scene.name, scene.frame_start, scene.frame_end, initial, markers, jumps)


def discover_scene_marks(scene, depsgraph):
    """Restore evaluation state, including a camera changed by bound markers."""
    frame, subframe, camera = scene.frame_current, scene.frame_subframe, scene.camera
    try:
        return _discover_scene_marks(scene, depsgraph)
    finally:
        scene.frame_set(frame, subframe=subframe)
        scene.camera = camera
