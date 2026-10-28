# SPDX-License-Identifier: GPL-3.0-or-later
"""Authored key times, captured before disposable FBX sampling/renaming."""
import math

POLICY = 'blender-keys-v1'


def curve_plan(curves, start, end):
    curves = [c for c in curves if len(c.keyframe_points)]
    authored = set()
    for curve in curves:
        for point in curve.keyframe_points:
            frame = float(point.co.x)
            if start <= frame <= end:
                if not math.isfinite(frame) or abs(frame-round(frame)) > 1e-5:
                    raise ValueError('Cascadeur requires whole-frame Blender keys; subframe keys cannot be imported exactly')
                authored.add(int(round(frame)))
    frames = sorted(authored | {start, end})

    def mode(curve, frame):
        points = sorted(curve.keyframe_points, key=lambda p: p.co.x)
        if frame < points[0].co.x or frame >= points[-1].co.x:
            return 'STEP' if curve.extrapolation == 'CONSTANT' else 'LINEAR'
        point = next(p for p in reversed(points) if p.co.x <= frame)
        return {'CONSTANT': 'STEP', 'LINEAR': 'LINEAR'}.get(point.interpolation, 'BEZIER')

    modes = {}
    for frame in frames[:-1]:
        kinds = {mode(curve, frame) for curve in curves}
        modes[str(frame-start)] = next(iter(kinds)) if len(kinds) == 1 else ('BEZIER' if kinds else 'STEP')
    return {'frames': [f-start for f in frames], 'source_frames': sorted(authored),
            'boundary_frames': sorted({start, end}-authored), 'interpolation': modes}


def plan(scene, rigs):
    from .common import curves, character_info, PLACEMENT_PATHS
    result = []
    for rig in rigs:
        source = [c for c in curves(rig) if c.data_path.startswith('pose.bones[')]
        obj = rig
        while obj:
            source.extend(c for c in curves(obj) if c.data_path in PLACEMENT_PATHS)
            obj = obj.parent
        result.append(dict(rig=rig.name, prefix=character_info(rig)['prefix'] if len(rigs) > 1 else None,
                           **curve_plan(source, scene.frame_start, scene.frame_end)))
    return {'policy': POLICY, 'characters': result}
