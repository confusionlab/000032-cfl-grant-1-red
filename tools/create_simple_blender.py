"""Create a NEW self-contained authoring file from the original source assets.

blender --background --factory-startup --python-exit-code 1 --python tools/create_simple_blender.py -- --assets ABSOLUTE_CUSTOM_PAINT --output ABSOLUTE_NEW_BLEND
Refuses to overwrite any existing file. Never opens or saves a source blend file.
"""
import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import simple_blender_tools as helpers
from simple_crowd import surface_scatter

parser = argparse.ArgumentParser()
parser.add_argument('--assets', required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
source = Path(args.assets).resolve()
output = Path(args.output).resolve()
if output.exists():
    raise FileExistsError(f'Refusing to overwrite {output}')
output.parent.mkdir(parents=True, exist_ok=True)
source_files = ['assets/human/human.blend', 'assets/crowd/crowd_system.blend', 'lookdev/palette.blend', 'animation/idle.blend']
hashes = {rel: hashlib.sha256((source / rel).read_bytes()).hexdigest() for rel in source_files}

bpy.ops.wm.read_factory_settings(use_empty=True)
assets = bpy.context.scene
assets.name = helpers.ASSET_SCENE
assets['sb_asset_scene'] = True
assets['sb_schema'] = 'simple-blender/1'
assets['sb_description'] = 'Editable shared masters. Geometry/material/rest-rig edits propagate to every shot.'

with bpy.data.libraries.load(str(source / source_files[0]), link=False) as (src, dst):
    dst.collections = ['Human']
human = dst.collections[0]
assets.collection.children.link(human)
crowd_group = surface_scatter()
with bpy.data.libraries.load(str(source / source_files[2]), link=False) as (src, dst):
    dst.materials = ['MAT_Red', 'MAT_Black', 'MAT_Ground']
palette = {m.name: m for m in dst.materials}
with bpy.data.libraries.load(str(source / source_files[3]), link=False) as (src, dst):
    dst.actions = ['Idle']
idle = dst.actions[0]
idle.use_fake_user = True
idle.name = 'Library · Relaxed Idle'

# The new file is intentionally independent from the old production pipeline.
# Append dependencies into this file, without changing any external library.
for group in [bpy.data.materials, bpy.data.node_groups, bpy.data.meshes, bpy.data.armatures, bpy.data.actions]:
    for item in list(group):
        if item.library:
            item.make_local()


def setup_scene(scene, end=120):
    engines = {i.identifier for i in scene.render.bl_rna.properties['engine'].enum_items}
    scene.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in engines else 'BLENDER_EEVEE_NEXT'
    scene.render.fps = 24
    scene.render.fps_base = 1.0
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.use_compositing = False
    scene.frame_start = 1
    scene.frame_end = end
    scene.unit_settings.system = 'METRIC'
    scene.world = world
    scene.view_settings.view_transform = 'AgX'
    if hasattr(scene, 'eevee'):
        scene.eevee.taa_render_samples = 32


world = bpy.data.worlds.new('Simple Blender · World')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.75, 0.75, 0.75, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.35
setup_scene(assets)

root = next(o for o in human.all_objects if o.type == 'EMPTY')
rig = next(o for o in human.all_objects if o.type == 'ARMATURE')
body = next(o for o in human.all_objects if o.type == 'MESH')
human.name = 'Asset.Human'
human['sb_asset_master'] = True
human['sb_asset_id'] = 'human'
root.location = (-6, 0, 0)
human.instance_offset = root.location
root['sb_id'] = 'human.root'
rig['sb_id'] = 'human.rig'
body['sb_id'] = 'human.body'
rig.show_in_front = True
rig.animation_data_create()
rig.animation_data.action = idle
if idle.slots:
    rig.animation_data.action_slot = idle.slots[0]
for obj in human.all_objects:
    obj['sb_source_provenance'] = source_files[0]
    if obj.type == 'MESH':
        for face in obj.data.polygons:
            face.use_smooth = True


def character_master(name, x, material, role):
    collection = bpy.data.collections.new('Asset.' + name)
    assets.collection.children.link(collection)
    collection['sb_asset_master'] = True
    collection['sb_asset_id'] = name.lower().replace('.', '-')
    collection.instance_offset = (x, 0, 0)
    mapping = {}
    for original in human.all_objects:
        obj = original.copy()
        obj.name = name + '.' + original.name.split('.')[-1]
        obj.animation_data_clear()
        obj['sb_id'] = name.lower() + '.' + original.type.lower()
        obj['sb_asset_id'] = collection['sb_asset_id']
        obj['custom_paint_layer'] = role
        collection.objects.link(obj)
        mapping[original] = obj
    for original, obj in mapping.items():
        obj.parent = mapping.get(original.parent)
        if original == root:
            obj.location = (x, 0, 0)
        if obj.type == 'MESH':
            for slot in obj.material_slots:
                slot.link = 'OBJECT'
                slot.material = material
            for modifier in obj.modifiers:
                if modifier.type == 'ARMATURE':
                    modifier.object = mapping[rig]
        if obj.type == 'ARMATURE':
            obj.animation_data_create()
            obj.animation_data.action = idle
            if idle.slots:
                obj.animation_data.action_slot = idle.slots[0]
    return collection


red = character_master('Red', -2, palette['MAT_Red'], 2)
black = character_master('Black', 2, palette['MAT_Black'], 3)
crowd_character = character_master('Crowd.Character', 6, palette['MAT_Black'], 3)


def set_input(modifier, label, value):
    socket = next(i for i in modifier.node_group.interface.items_tree if i.item_type == 'SOCKET' and i.in_out == 'INPUT' and i.name == label)
    properties = getattr(modifier, 'properties', None)
    if properties is not None and hasattr(properties, 'inputs'):
        getattr(properties.inputs, socket.identifier).value = value
    else:
        modifier[socket.identifier] = value


crowd_asset = bpy.data.collections.new('Asset.Crowd')
assets.collection.children.link(crowd_asset)
crowd_asset['sb_asset_master'] = True
crowd_asset['sb_asset_id'] = 'crowd'
crowd_asset.instance_offset = (0, 15, 0)
scatter = bpy.data.objects.new('Crowd.Scatter', bpy.data.meshes.new('Crowd.ControllerMesh'))
crowd_asset.objects.link(scatter)
scatter.location = (0, 15, 0)
scatter['sb_id'] = 'crowd.scatter'
scatter['custom_paint_layer'] = 3
scatter['sb_source_provenance'] = source_files[1]
modifier = scatter.modifiers.new('Crowd Controls', 'NODES')
modifier.node_group = crowd_group
for label, value in {'Character Source': crowd_character, 'Population': 36, 'Area Width': 12.0, 'Area Depth': 8.0}.items():
    set_input(modifier, label, value)

environment = bpy.data.collections.new('Asset.Ground')
assets.collection.children.link(environment)
environment['sb_asset_master'] = True
environment['sb_asset_id'] = 'ground'
ground_mesh = bpy.data.meshes.new('Ground.SharedMesh')
ground_mesh.from_pydata([(-25, -25, 0), (25, -25, 0), (25, 25, 0), (-25, 25, 0)], [], [(0, 1, 2, 3)])
ground_mesh.materials.append(palette['MAT_Ground'])
ground = bpy.data.objects.new('Ground', ground_mesh)
ground['sb_id'] = 'ground.mesh'
ground['custom_paint_layer'] = 1
environment.objects.link(ground)


def camera_and_lights(scene, location=(11, -18, 10), target=(0, 2, 1)):
    collection = bpy.data.collections.new(scene.name + ' · Camera & Lights')
    scene.collection.children.link(collection)
    camera = bpy.data.objects.new(scene.name + '.Camera', bpy.data.cameras.new(scene.name + '.Lens'))
    collection.objects.link(camera)
    camera.location = location
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = 50
    camera.data.clip_end = 200
    scene.camera = camera
    for name, position, power, angle in [('Key', (4, -6, 10), 3.0, 0.12), ('Fill', (-6, 2, 6), 0.8, 0.2)]:
        light = bpy.data.objects.new(scene.name + '.' + name, bpy.data.lights.new(scene.name + '.' + name, 'SUN'))
        collection.objects.link(light)
        light.location = position
        light.rotation_euler = (Vector((0, 0, 0)) - light.location).to_track_quat('-Z', 'Y').to_euler()
        light.data.energy = power
        light.data.angle = angle
    return camera


camera_and_lights(assets, (15, -24, 16), (0, 6, 1))
edit = bpy.data.scenes.new(helpers.EDIT_SCENE)
setup_scene(edit, 360)
edit['sb_schema'] = 'simple-blender/1'
edit['sb_description'] = 'Master cut. Trim/reorder Scene Strips. Animate in SH scenes; edit shared masters in 01_ASSETS.'
editor = edit.sequence_editor_create()
for index, name in enumerate(['SH010_Opening', 'SH020_Movement', 'SH030_Ending']):
    scene = bpy.data.scenes.new(name)
    setup_scene(scene)
    scene['sb_shot'] = True
    scene['sb_shot_id'] = name.split('_')[0]
    scene['sb_description'] = 'Clean staging starter. Pose/keyframe the shot rigs; move the .Control handles.'
    collection = bpy.data.collections.new(name + ' · Asset Instances')
    collection['sb_shot_assets'] = True
    scene.collection.children.link(collection)
    bpy.context.window.scene = scene
    for asset, label, location in [(red, name + '.Red', (-1.2, 0, 0)), (black, name + '.Black', (1.2, 0, 0)), (crowd_asset, name + '.Crowd', (0, 7, 0)), (environment, name + '.Ground', (0, 0, 0))]:
        local, handle = helpers.instance_asset(asset, scene, label, location)
        # Fresh independent relaxed starting actions; no invented animation.
        for obj in local.objects:
            if obj.type == 'ARMATURE':
                obj.animation_data_create()
                obj.animation_data.action = idle.copy()
                obj.animation_data.action.name = label + ' · Pose'
                if obj.animation_data.action.slots:
                    obj.animation_data.action_slot = obj.animation_data.action.slots[0]
            if obj.get('sb_source_id') == 'crowd.state':
                obj.hide_render = True
                obj.hide_set(True)
    camera = camera_and_lights(scene)
    if index == 1:
        camera.location = (7, -13, 7)
        camera.rotation_euler = (Vector((0, 2, 1)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    if index == 2:
        camera.location = (0, -10, 3.5)
        camera.rotation_euler = (Vector((0, 0, 1)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.frame_set(1)
    strip = editor.strips.new_scene(name, scene, 2, 1 + index * 120)
    strip.scene_input = 'CAMERA'
    strip.color_tag = ('COLOR_01', 'COLOR_04', 'COLOR_05')[index]
    edit.timeline_markers.new(name, frame=1 + index * 120)
editor.channels[1].name = 'Shots · Scene Strips'
editor.channels[0].name = 'Soundtrack · add audio here'

readme = '''SIMPLE BLENDER / RED

00_EDIT: master Video Sequencer. Three empty-animation starter shots, 120 frames
each, at 24 fps / 1920 x 1080. Trim and reorder the Scene Strips here.
01_ASSETS: shared editable Human, Red, Black, Crowd.Character, Crowd and Ground.
SH010 / SH020 / SH030: independent camera, layout, rigs, pose Actions and lights.

SHARED ASSET UPDATES
Edit Mode changes to the shared Human mesh propagate to both main characters
and the crowd, in every shot. Material edits and compatible rest-rig edits are
also shared. Red and Black use object-level material assignments over the same
Human mesh. For a deliberate identity-only geometry variant, make that mesh
single-user in ASSETS, then Refresh All Asset Instances.

Move/rotate the shot's .Control Empty to stage an actor or crowd. Pose and
keyframe the shot's Rig in Pose Mode. Actions are independent for each shot.
Animation is a clean relaxed starting pose, not a replacement of your old edit.

RUN THE TOOLS
Open Simple Blender.command launches this file in a NEW Blender process and
loads the Simple Blender sidebar, without installing or replacing an add-on.
Alternatively open the embedded Simple Blender Tools.py in the Text Editor
and Run Script (Alt-P). No automatic script execution is required.

N sidebar > Simple Blender: Assets / Master Edit / shot buttons,
Add Shared Asset, Duplicate as Independent Shot, Refresh All Asset Instances.
Use Refresh after adding/removing master parts or changing master modifiers.
Geometry/material/rest-rig datablock edits propagate immediately even without
the helper. Root placement belongs on .Control, not on the internal asset parts.
For an intentional local internal transform, set sb_local_transform=True.
Prefix a shot-only modifier with Shot. so Refresh preserves it.

Crowd Controls on each shot's Crowd.Scatter object provide average population,
seed, dimensions, facing and scale. Standard Distribute Points on Faces feeds
Instance on Points; characters remain instances, without realized geometry.
Its source collection is Asset.Crowd.Character. Crowd characters share a pose;
add a rigged Crowd.Character asset for an individually animated crowd member.

New bones/accessories: Refresh to include them. Renamed/replaced bones require
an explicit animation migration; old actions are never silently retargeted.
New shared shape keys affect all users of a shared mesh datablock.

All assets are appended and self-contained in THIS new file. The old Custom
Paint scenes/libraries are not modified, and later edits there do not change
this separate authoring project. See source-provenance.json for source hashes.

This file is Blender authoring setup only. The three.js sequencer bridge has
not been implemented here. No Blender paint geometry or render is an input.
Keep originals and attribution. Original third-party asset rights still apply.
'''
text = bpy.data.texts.new('START HERE')
text.write(readme)
runtime_path = Path(helpers.__file__)
tools_text = bpy.data.texts.new('Simple Blender Tools.py')
tools_text.write(runtime_path.read_text())
tools_text.use_module = False
helpers.register()

# Keep a compact, useful workspace set. Opening the new file shows a shot's
# camera; Edit opens the master sequencer, Assets opens the masters.
bpy.context.window.scene = bpy.data.scenes['SH010_Opening']
layout = bpy.data.workspaces.get('Layout')
if layout:
    layout.name = 'Animate'
for workspace in bpy.data.workspaces:
    bpy.context.window.workspace = workspace
    if workspace.name == 'Animation':
        workspace.name = 'Edit'
    elif workspace.name == 'Modeling':
        workspace.name = 'Assets'
    elif workspace.name == 'Scripting':
        workspace.name = 'Tools'
    for screen in workspace.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.shading.type = 'SOLID'
                space.shading.light = 'STUDIO'
                space.shading.color_type = 'MATERIAL'
                space.overlay.show_relationship_lines = False
                space.region_3d.view_perspective = 'CAMERA'
                space.region_3d.view_camera_zoom = 0
                space.show_region_ui = True
            if area.type == 'TEXT_EDITOR':
                area.spaces.active.text = text
    if workspace.name == 'Edit':
        areas = sorted([a for screen in workspace.screens for a in screen.areas if a.type == 'VIEW_3D'], key=lambda a: a.width*a.height, reverse=True)
        if areas:
            areas[0].type = 'SEQUENCE_EDITOR'
            if areas[0].spaces.active.type == 'SEQUENCE_EDITOR':
                areas[0].spaces.active.view_type = 'SEQUENCER_PREVIEW'
                areas[0].spaces.active.show_region_ui = True
if layout:
    bpy.context.window.workspace = layout
bpy.data.batch_remove(ids=[workspace for workspace in bpy.data.workspaces if workspace.name not in {'Animate', 'Edit', 'Assets', 'Tools'}])

# Save the masters' rest geometry through all instance data, not external paths.
for image in bpy.data.images:
    if image.source == 'FILE' and not image.packed_file:
        try:
            image.pack()
        except RuntimeError:
            pass
bpy.context.view_layer.update()
assets.frame_set(1)
from simple_character_rig import repair as repair_main_character
repair_main_character()
bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=False, compress=True)
# Blender may retain unused append-library handles until the file is reopened.
# verify_simple_blender.py checks the saved file has no external libraries.
for rel, digest in hashes.items():
    if hashlib.sha256((source / rel).read_bytes()).hexdigest() != digest:
        raise RuntimeError('Source changed during creation: ' + rel)
(output.parent / 'START HERE.txt').write_text(readme)
shutil.copy2(runtime_path, output.parent / 'Simple Blender Tools.py')
launcher = '''#!/bin/zsh
set -eu
task_dir="${0:A:h}"
open -na "/Applications/Blender/Blender.app" --args "$task_dir/Simple Blender.blend" --python "$task_dir/Simple Blender Tools.py"
'''
(output.parent / 'Open Simple Blender.command').write_text(launcher)
(output.parent / 'Open Simple Blender.command').chmod(0o755)
(output.parent / 'source-provenance.json').write_text(json.dumps({'schema':'simple-blender-provenance/1','sourceRoot':str(source),'sourceHashes':hashes,'output':str(output),'blender':bpy.app.version_string,'assetData':'Original Human mesh/rig, original palette and crowd node system; no paint engine.'}, indent=2))
print('SIMPLE_BLENDER_CREATED', str(output), flush=True)
