"""Migrate a COPY of Simple Blender; never saves over the supplied input."""
import argparse
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from simple_crowd import surface_scatter

p = argparse.ArgumentParser()
p.add_argument('--source', required=True)
p.add_argument('--output', required=True)
a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
source, output = Path(a.source).resolve(), Path(a.output).resolve()
if output.exists() or source == output:
    raise ValueError('Migration requires a new output file')
bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False)
groups = {m.node_group for o in bpy.data.objects if o.get('sb_source_id', o.get('sb_id')) == 'crowd.scatter' for m in o.modifiers if m.type == 'NODES'}
for group in groups:
    surface_scatter(group)
for obj in list(bpy.data.objects):
    if obj.get('sb_source_id', obj.get('sb_id')) == 'crowd.state':
        bpy.data.objects.remove(obj, do_unlink=True)
note = bpy.data.texts.get('CROWD · Surface Scatter') or bpy.data.texts.new('CROWD · Surface Scatter')
note.clear()
note.write('Crowd uses Distribute Points on Faces → Instance on Points.\n'
           'Population is the average count (density × surface area); actual count varies by seed.\n'
           'Edit Area Width/Depth, Seed, facing and scale on each Crowd.Scatter modifier.\n'
           'Edit Asset.Crowd.Character to update the shared prototype across all shots.\n'
           'Characters stay instanced. No per-agent state mesh or realized geometry.\n'
           'Animate Crowd.Control for root motion; individual performances use rigged extras.\n')
bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=False, compress=True)
print('SURFACE_CROWD_SAVED', output, flush=True)
