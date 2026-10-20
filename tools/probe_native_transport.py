"""Read-only native refraction and lighting configuration."""
import bpy, sys, json
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index('--') + 1], load_ui=False, use_scripts=False)
for s in bpy.data.scenes:
    if s.name not in ['dance', 'hug']:
        continue
    print('NATIVE_TRANSPORT', s.name, {p.identifier: str(getattr(s.eevee, p.identifier)) for p in s.eevee.bl_rna.properties if p.identifier != 'rna_type'}, flush=True)
for m in bpy.data.materials:
    if m.use_nodes:
        paths = [(n.name, [(o.name, [(l.to_node.name, l.to_socket.name) for l in o.links]) for o in n.outputs if o.is_linked]) for n in m.node_tree.nodes if n.type == 'LIGHT_PATH']
        if paths:print('NATIVE_SOURCE_RAY_SWITCHES', m.name, paths, flush=True)
    if 'paint' not in m.name.lower():
        continue
    print('NATIVE_MATERIAL', m.name, {p.identifier: str(getattr(m, p.identifier)) for p in m.bl_rna.properties if any(x in p.identifier for x in ['surface_render', 'transparency', 'refraction', 'thickness'])}, flush=True)
for group in [g for g in bpy.data.node_groups if g.bl_idname == 'ShaderNodeTree'] + [m.node_tree for m in bpy.data.materials if m.use_nodes]:
    for n in group.nodes:
        if n.type == 'TEX_IMAGE' and n.image:
            print('NATIVE_TEXTURE', group.name, n.name, n.image.name, n.interpolation, n.extension, n.image.colorspace_settings.name, list(n.image.size), flush=True)
