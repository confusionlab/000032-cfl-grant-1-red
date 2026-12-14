"""Replace Red camera shake with Geometry Nodes (Blender 5.2+).

Runs on a new copy from the CLI; can also be applied to the live scene after
backing it up. The artist's animated camera and its lens remain untouched.
"""
import argparse
import json
import math
import sys
from pathlib import Path
import bpy
from mathutils import Matrix


def convert_shake(verify=True):
    scene = bpy.data.scenes['SH020_Movement']
    control = bpy.data.objects['SH020_Movement.Camera']
    camera = bpy.data.objects['SH020_Movement.Camera.Render']
    shake = bpy.data.objects['SH020.Red.CameraShake']
    source = bpy.data.objects['SH020.Red.CameraNoise']
    assert camera.parent == shake and shake.parent == control
    assert not shake.modifiers and not shake.constraints
    assert not shake.animation_data.action, 'Animated shake amount needs migration first'
    previous, frame = bpy.context.window.scene, scene.frame_current
    bpy.context.window.scene = scene
    amount = float(shake['Shake Amount'])
    # Blender 5.2 supports a native Geometry Nodes modifier on an Empty.
    # The camera reads its matrix attribute via a native Geometry Attribute
    # constraint, so no drivers or frame handlers are needed.
    shake.animation_data_clear()
    shake.matrix_basis = Matrix.Identity(4)
    del shake['Shake Amount']
    shake['purpose'] = 'Camera Shake Geometry Nodes modifier: Amount, Speed, Translation, Rotation, Seed.'
    tree = bpy.data.node_groups.new('Camera Shake · Red', 'GeometryNodeTree')
    tree.is_modifier = True
    output = tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    specs = [
        ('Shake Amount', 1., 0., 3., '0 disables; 1 default; 2 doubles the shake.'),
        ('Speed', 2.4, 0., 20., 'Noise speed in cycles per second.'),
        ('Translation', .036, 0., 1., 'Peak-to-peak translation amplitude in meters.'),
        ('Rotation', math.radians(1.04), 0., math.pi/4, 'Peak-to-peak rotation amplitude.'),
        ('Seed', 17., 0., 10000., 'Change the noise pattern.')]
    ids = {}
    for name, value, minimum, maximum, description in specs:
        socket = tree.interface.new_socket(name=name, in_out='INPUT', socket_type='NodeSocketFloat')
        socket.default_value, socket.min_value, socket.max_value = value, minimum, maximum
        socket.description = description
        if name == 'Translation': socket.subtype = 'DISTANCE'
        if name == 'Rotation': socket.subtype = 'ANGLE'
        ids[name] = socket.identifier
    nodes, links = tree.nodes, tree.links
    def node(kind, name, x, y):
        n = nodes.new(kind); n.label = name; n.location = (x, y); n.width = 180
        return n
    def link(a, out, b, inp): links.new(a.outputs[out], b.inputs[inp])
    inputs = node('NodeGroupInput', 'Shake controls', -1000, 80)
    time = node('GeometryNodeInputSceneTime', 'Animation time', -1000, 400)
    speed = node('ShaderNodeMath', 'Time × speed', -770, 400); speed.operation = 'MULTIPLY'
    link(time, 'Seconds', speed, 0); link(inputs, 'Speed', speed, 1)
    transform = node('FunctionNodeCombineTransform', 'Camera-local shake', 170, 200)
    for row, (name, seed_offset, axis_scale) in enumerate([
        ('Translation', (0., 0., 0.), (1., .667, .444)),
        ('Rotation', (117., 39., 61.), (1., .769, .442))]):
        y = 300 - row*450
        noise = node('ShaderNodeTexNoise', name+' noise', -530, y)
        noise.noise_dimensions = '4D'; noise.inputs['Scale'].default_value = 1.
        noise.inputs['Detail'].default_value = 1.; noise.inputs['Vector'].default_value = seed_offset
        # Seed affects the independent constant spatial position; time is W.
        seed = node('ShaderNodeVectorMath', name+' seed', -770, y-210); seed.operation = 'ADD'
        seed.inputs[0].default_value = seed_offset
        link(inputs, 'Seed', seed, 1); link(seed, 'Vector', noise, 'Vector'); link(speed, 'Value', noise, 'W')
        center = node('ShaderNodeVectorMath', 'Center noise around zero', -300, y); center.operation='SUBTRACT'
        center.inputs[1].default_value = (.5, .5, .5); link(noise,'Color',center,0)
        axes = node('ShaderNodeVectorMath', 'Axis balance', -300, y-180); axes.operation='MULTIPLY'
        axes.inputs[1].default_value=axis_scale; link(center,'Vector',axes,0)
        strength = node('ShaderNodeMath', name+' × amount', -530, y-260); strength.operation='MULTIPLY'
        link(inputs,name,strength,0); link(inputs,'Shake Amount',strength,1)
        scale=node('ShaderNodeVectorMath', name+' amplitude',-60,y);scale.operation='SCALE'
        link(axes,'Vector',scale,0);link(strength,'Value',scale,'Scale')
        if name=='Translation':link(scale,'Vector',transform,'Translation')
        else:
            rotation=node('FunctionNodeEulerToRotation','Euler rotation',170,-180)
            link(scale,'Vector',rotation,'Euler');link(rotation,'Rotation',transform,'Rotation')
    points=node('GeometryNodePoints','Single control point',170,480);points.inputs['Count'].default_value=1;points.inputs['Radius'].default_value=0.
    store=node('GeometryNodeStoreNamedAttribute','Output camera transform',420,400)
    store.data_type='FLOAT4X4';store.domain='POINT';store.inputs['Name'].default_value='camera_shake'
    link(points,'Points',store,'Geometry');link(transform,'Transform',store,'Value')
    out=node('NodeGroupOutput','Shake output',670,400);link(store,'Geometry',out,'Geometry')
    layout_nodes(tree)
    modifier=shake.modifiers.new('Camera Shake','NODES');modifier.node_group=tree
    for name,value,*_ in specs: getattr(modifier.properties.inputs,ids[name]).value=amount if name=='Shake Amount' else value
    camera.parent=control;camera.matrix_parent_inverse=Matrix.Identity(4)
    camera.matrix_basis=Matrix.Identity(4)
    constraint=camera.constraints.new('GEOMETRY_ATTRIBUTE');constraint.name='Geometry Nodes · Camera Shake'
    constraint.target=shake;constraint.attribute_name='camera_shake';constraint.data_type='FLOAT4X4'
    constraint.domain='POINT';constraint.sample_index=0;constraint.apply_target_transform=False
    constraint.mix_mode='AFTER_FULL'
    if source.animation_data and source.animation_data.action:source.animation_data.action.use_fake_user=True
    bpy.data.objects.remove(source,do_unlink=True)
    note=bpy.data.texts.get('SH020 · Camera controls') or bpy.data.texts.new('SH020 · Camera controls')
    note.clear();note.write('Red camera follows Red through CameraFollow > CameraOffset > original animated Camera.\n'
        'Select SH020.Red.CameraShake > Modifiers > Camera Shake.\n'
        'Shake Amount: 0 off, 1 default, 2 double. Speed, Translation, Rotation and Seed are also exposed and can be keyframed.\n'
        'The complete procedural signal is generated inside Camera Shake · Red Geometry Nodes. The render camera reads its matrix attribute through a native Geometry Attribute constraint. No drivers, frame handlers or add-ons.\n')
    report=verify_shake(scene,control,camera,shake,modifier,ids) if verify else {}
    getattr(modifier.properties.inputs,ids['Shake Amount']).value=amount;shake.update_tag();scene.frame_set(frame)
    bpy.context.window.scene=previous;bpy.context.view_layer.update()
    return dict(report,shake=shake.name,nodeGroup=tree.name,modifier=modifier.name,inputIdentifiers=ids,amount=amount)


def layout_nodes(tree):
    # Give the tall Noise Texture nodes room, with separate signal rows.
    locations = [(-1450, 200), (-1450, 1050), (-1200, 1050), (450, 650),
                 (-900, 900), (-1200, 650), (-650, 900), (-400, 900),
                 (-650, 550), (-150, 900),
                 (-900, -100), (-1200, -350), (-650, -100), (-400, -100),
                 (-650, -450), (-150, -100), (100, -100),
                 (450, 1050), (700, 1050), (950, 1050)]
    assert len(tree.nodes) == len(locations)
    for n, location in zip(tree.nodes, locations): n.location = location


def verify_shake(scene,control,camera,shake,modifier,ids):
    frame=scene.frame_current; amount=getattr(modifier.properties.inputs,ids['Shake Amount']).value
    def set_amount(value):getattr(modifier.properties.inputs,ids['Shake Amount']).value=value;shake.update_tag();bpy.context.view_layer.update()
    errors=[];translations=[];rotations=[]
    set_amount(0.)
    for f in range(scene.frame_start,scene.frame_end+1):
        scene.frame_set(f);a,b=camera.matrix_world,control.matrix_world
        errors.append(max(abs(a[r][c]-b[r][c]) for r in range(4) for c in range(4)))
    assert max(errors)<.0001,('Zero amount changed framing',max(errors))
    set_amount(1.)
    for f in range(scene.frame_start,scene.frame_end+1):
        scene.frame_set(f);a,b=camera.matrix_world,control.matrix_world
        translations.append((a.translation-b.translation).length)
        rotations.append(a.to_quaternion().rotation_difference(b.to_quaternion()).angle)
    assert .001<max(translations)<.04,('Translation invalid',max(translations))
    assert .001<max(rotations)<math.radians(1.5),('Rotation invalid',max(rotations))
    scene.frame_set(83);a=camera.matrix_world.copy();set_amount(2.);b=camera.matrix_world.copy()
    c=control.matrix_world.copy();ratio=(b.translation-c.translation).length/(a.translation-c.translation).length
    assert abs(ratio-2.)<.03,('Amount did not double translation',ratio)
    assert camera.constraints[-1].is_valid
    assert not shake.animation_data or not shake.animation_data.drivers
    set_amount(amount);scene.frame_set(frame)
    return {'framesVerified':len(errors),'zeroAmountWorldMatrixError':max(errors),
            'maximumTranslationMeters':max(translations),'maximumRotationDegrees':math.degrees(max(rotations)),
            'doubleAmountTranslationRatio':ratio}


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);output=Path(a.output).resolve();assert not output.exists()
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.source).resolve()),use_scripts=False)
    report=convert_shake();bpy.ops.wm.save_as_mainfile(filepath=str(output),check_existing=False,compress=True)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print('GN_SHAKE_VERIFIED',json.dumps(report),flush=True)
if __name__=='__main__':main()
