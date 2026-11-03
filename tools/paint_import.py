"""Paint-only source filtering. Call only inside an isolated Blender exporter."""
import re


def is_floor_object(obj):
    # Match the floor mesh, not Ground controllers, Background, or crowd shadows.
    return obj.type == 'MESH' and re.search(
        r'(?:^|[.:/\\\s_-])(?:ground|floor)(?:[._-]\d+)?$', obj.name,
        re.IGNORECASE,
    ) is not None


def exclude_floor_objects(bpy):
    excluded = []
    for obj in bpy.data.objects:
        if is_floor_object(obj):
            # Keep datablocks and references: procedural crowds can depend on
            # this surface even though it must not appear in paint or lighting.
            obj.hide_render = True
            excluded.append(obj.name)
    return sorted(excluded)
