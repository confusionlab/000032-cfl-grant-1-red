"""Import the artist's two person meshes into a NEW Simple Blender copy.

The input blend and person library are never saved. Existing rigged assets,
shot poses, placement controls and scatter settings are retained.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from simple_crowd import surface_scatter


def inputs(modifier):
    return {s.name: getattr(modifier.properties.inputs, s.identifier)
            for s in modifier.node_group.interface.items_tree
            if s.item_type == 'SOCKET' and s.in_out == 'INPUT'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--people', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--provenance', required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    source, people, output = (Path(p).resolve() for p in (args.source, args.people, args.output))
    if output.exists() or output in {source, people}:
        raise ValueError('A new output path is required')
    hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (source, people)}
    bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False)
    if any(c.get('sb_asset_id') == 'crowd.people' for c in bpy.data.collections):
        raise ValueError('This file already contains the person crowd; edit its shared masters directly')
    original_scene = bpy.context.window.scene
    assets = bpy.data.scenes['01_ASSETS']
    bpy.context.window.scene = assets
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    previous = bpy.data.collections['Asset.Crowd.Character']
    bounds = [o.matrix_world @ Vector(v) for o in previous.all_objects
              if o.type == 'MESH' for v in o.evaluated_get(dg).bound_box]
    height = max(v.z for v in bounds) - min(v.z for v in bounds)
    with bpy.data.libraries.load(str(people), link=False) as (src, dst):
        if not {'Person.005', 'Person.006'} <= set(src.objects):
            raise ValueError('The captured library must contain Person.005 and Person.006')
        dst.objects = ['Person.005', 'Person.006']
    collection = bpy.data.collections.new('Asset.Crowd.People')
    assets.collection.children.link(collection)
    collection['sb_asset_master'] = True
    collection['sb_asset_id'] = 'crowd.people'
    collection['sb_crowd_variants'] = 2
    # Put the people beside the retained rigged extra in the asset scene.
    collection.instance_offset = (9, 0, 0)
    for obj in dst.objects:
        collection.objects.link(obj)
    bpy.context.view_layer.update()
    bounds = {o: [Vector(v) for v in o.evaluated_get(dg).bound_box] for o in dst.objects}
    tallest = max(max(v.z for v in vs) - min(v.z for v in vs) for vs in bounds.values())
    factor = height / tallest
    material = next(s.material for o in previous.all_objects if o.type == 'MESH'
                    for s in o.material_slots if s.material)
    provenance = json.loads(Path(args.provenance).read_text())
    for obj in dst.objects:
        obj.data = obj.data.copy()
        obj.data.transform(Matrix.Scale(factor, 4))
        obj.location = (9, 0, -min(v.z for v in bounds[obj]) * factor)
        obj['sb_id'] = 'crowd.people.' + obj.name
        obj['custom_paint_layer'] = 3
        obj['sb_source_provenance'] = provenance['file'] + ' / People.001 / ' + obj.name
        for slot in obj.material_slots:
            slot.link = 'OBJECT'
            slot.material = material
    scatters = [o for o in bpy.data.objects if o.get('sb_source_id', o.get('sb_id')) == 'crowd.scatter']
    modifiers = [next(m for m in o.modifiers if m.type == 'NODES') for o in scatters]
    for group in {m.node_group for m in modifiers}:
        surface_scatter(group)
    for modifier in modifiers:
        settings = inputs(modifier)
        settings['Character Source'].value = collection
        settings['Pick Character'].value = True
    # Update sync baselines for just the new prototype controls. Existing
    # population/area/seed/facing/scale overrides retain their prior baselines.
    for obj, modifier in zip(scatters, modifiers):
        baseline = json.loads(obj.get('sb_gn_defaults', '{}'))
        for socket in modifier.node_group.interface.items_tree:
            if socket.name in {'Character Source', 'Pick Character'} and socket.in_out == 'INPUT':
                baseline[modifier.name + '/' + socket.identifier] = ('ID:' + collection.name_full) if socket.name == 'Character Source' else True
        if baseline:
            obj['sb_gn_defaults'] = json.dumps(baseline)
    # Existing manual part placement must survive the bridge's routine refresh.
    # Older authoring files may contain an edited rig before its local flag was set.
    for instance in bpy.data.collections:
        if not instance.get('sb_instance'):
            continue
        asset = instance.get('sb_asset')
        originals = list(asset.all_objects)
        for obj in instance.objects:
            original = obj.get('sb_asset_object')
            if not original or obj.get('sb_local_transform'):
                continue
            expected = original.matrix_basis.copy()
            if original.parent not in originals:
                parent = original.parent
                while parent is not None:
                    expected = parent.matrix_basis @ expected
                    parent = parent.parent
                expected = Matrix.Translation(-asset.instance_offset) @ expected
            if max(abs(a-b) for r1,r2 in zip(expected, obj.matrix_basis) for a,b in zip(r1,r2)) > 1e-5:
                obj['sb_local_transform'] = True
    note = bpy.data.texts.get('CROWD · Surface Scatter') or bpy.data.texts.new('CROWD · Surface Scatter')
    note.clear()
    note.write('Crowd uses original Person.005 / Person.006 from the artist\'s People.001 collection.\n'
               'Asset.Crowd.People contains the editable Mirror/Subdivision meshes.\n'
               'One variant is randomly chosen per point; characters stay instanced.\n'
               'The two masters overlap at the same origin: hide one locally to edit the other.\n'
               'Their relative heights are preserved, scaled to the existing character height and grounded.\n'
               'The previous rigged Crowd.Character remains available as an independent extra.\n')
    bpy.context.window.scene = original_scene
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=False, compress=True)
    for path, checksum in hashes.items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != checksum:
            raise RuntimeError('Input changed: ' + path)
    report = {'sourceHashes': hashes, 'artistSource': provenance['file'], 'sourceCollection': 'People.001',
              'variants': [o.name for o in dst.objects], 'scale': factor, 'referenceHeight': height,
              'relativeHeightsPreserved': True, 'scatterCount': len(scatters), 'output': str(output)}
    output.with_suffix('.people-provenance.json').write_text(json.dumps(report, indent=2))
    print('PEOPLE_CROWD_SAVED', json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
