"""Add Red's travel multiplier to the existing editable path; never save files.

Run install() in the intended Blender file. This changes only the path property
and its existing Follow Path driver, leaving all animation actions untouched.
"""
import math

import bpy


PATH = 'SH020.Red.RunPath'
FOLLOWER = 'SH020.Red.PathFollow'
CONSTRAINT = 'Follow editable Red run path'
SPEED = 'Path Speed'
EXPRESSION = 'min(max(progress * speed, 0.0), 1.0)'


def install(speed=2.0):
    if not math.isfinite(speed) or speed < 0:
        raise ValueError('Path Speed must be finite and nonnegative')
    path = bpy.data.objects[PATH]
    follower = bpy.data.objects[FOLLOWER]
    constraint = follower.constraints[CONSTRAINT]
    if (constraint.type != 'FOLLOW_PATH' or constraint.target != path
            or not constraint.use_fixed_location):
        raise ValueError('Expected the existing fixed-position Red path follower')
    driver_path = constraint.path_from_id('offset_factor')
    fcurve = follower.animation_data.drivers.find(driver_path)
    if fcurve is None or fcurve.driver.expression not in {'progress', EXPRESSION}:
        raise ValueError('Unexpected path driver; refusing to replace artist edits')
    driver = fcurve.driver
    variables = {v.name: v for v in driver.variables}
    progress = variables.get('progress')
    if (progress is None or progress.type != 'SINGLE_PROP'
            or progress.targets[0].id != path
            or progress.targets[0].data_path != '["Path Progress"]'
            or set(variables) - {'progress', 'speed'}):
        raise ValueError('Unexpected path driver inputs')
    if 'speed' in variables:
        variable = variables['speed']
        if (variable.type != 'SINGLE_PROP' or variable.targets[0].id != path
                or variable.targets[0].data_path != '["Path Speed"]'):
            raise ValueError('Unexpected existing speed input')

    path[SPEED] = float(speed)
    path.id_properties_ui(SPEED).update(
        min=0.0, soft_min=0.0, soft_max=4.0, default=1.0,
        precision=2, description=(
            'Route travel only: 1 = original, 2 = twice as fast, 0 = hold at '
            'start. Clamps at route end. Does not retime the body animation.'))
    if 'speed' not in variables:
        variable = driver.variables.new()
        variable.name = 'speed'
        variable.type = 'SINGLE_PROP'
        variable.targets[0].id_type = 'OBJECT'
        variable.targets[0].id = path
        variable.targets[0].data_path = '["Path Speed"]'
    driver.expression = EXPRESSION
    path.update_tag()
    follower.update_tag()
    return {'object': path.name, 'property': SPEED, 'speed': path[SPEED]}
