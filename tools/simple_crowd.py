"""Plain surface scatter. Characters remain collection instances in Blender."""
import bpy


def surface_scatter(group=None):
    group = group or bpy.data.node_groups.new('Simple Blender · Crowd Scatter', 'GeometryNodeTree')
    group.nodes.clear()
    group['sb_surface_scatter'] = 1
    specs = [
        ('Character Source', 'NodeSocketCollection', None),
        ('Pick Character', 'NodeSocketBool', False),
        ('Population', 'NodeSocketInt', 36),
        ('Seed', 'NodeSocketInt', 29),
        ('Area Width', 'NodeSocketFloat', 12.0),
        ('Area Depth', 'NodeSocketFloat', 8.0),
        ('Character Scale', 'NodeSocketFloat', 1.0),
        ('Scale Variation', 'NodeSocketFloat', .07),
        ('Facing Angle', 'NodeSocketFloat', 0.0),
        ('Facing Variation', 'NodeSocketFloat', 1.1),
        ('Points Only', 'NodeSocketBool', False),
    ]
    names = {s[0] for s in specs}
    for item in list(group.interface.items_tree):
        if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.name not in names:
            group.interface.remove(item)
    for name, kind, default in specs:
        socket = next((s for s in group.interface.items_tree if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and s.name == name), None)
        if socket is None:
            socket = group.interface.new_socket(name=name, in_out='INPUT', socket_type=kind)
            if default is not None:
                socket.default_value = default
        if name in {'Population', 'Area Width', 'Area Depth', 'Character Scale', 'Scale Variation', 'Facing Variation'}:
            socket.min_value = 0 if name in {'Population', 'Scale Variation', 'Facing Variation'} else .001
        if name == 'Population':
            socket.description = 'Average population: converted to points per square meter. Random surface distribution varies the exact count.'
        if name == 'Points Only':
            socket.hide_in_modifier = True
    if not any(s.item_type == 'SOCKET' and s.in_out == 'OUTPUT' for s in group.interface.items_tree):
        group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nodes, links = group.nodes, group.links
    def node(kind, name, xy):
        n = nodes.new(kind); n.name = name; n.location = xy
        return n
    def link(a, out, b, inp):
        links.new(a.outputs[out], b.inputs[inp])
    def math(op, name, xy):
        n = node('ShaderNodeMath', name, xy); n.operation = op
        return n
    inp = node('NodeGroupInput', 'Controls', (-900, 300))
    out = node('NodeGroupOutput', 'Output', (1150, 300))
    grid = node('GeometryNodeMeshGrid', 'Scatter Surface', (-650, 450))
    grid.inputs['Vertices X'].default_value = 2
    grid.inputs['Vertices Y'].default_value = 2
    link(inp, 'Area Width', grid, 'Size X'); link(inp, 'Area Depth', grid, 'Size Y')
    area = math('MULTIPLY', 'Surface Area', (-650, 150))
    link(inp, 'Area Width', area, 0); link(inp, 'Area Depth', area, 1)
    density = math('DIVIDE', 'Population / Area', (-450, 100))
    link(inp, 'Population', density, 0); link(area, 0, density, 1)
    scatter = node('GeometryNodeDistributePointsOnFaces', 'Distribute Points on Faces', (-200, 450))
    scatter.distribute_method = 'RANDOM'
    link(grid, 'Mesh', scatter, 'Mesh'); link(density, 0, scatter, 'Density'); link(inp, 'Seed', scatter, 'Seed')
    collection = node('GeometryNodeCollectionInfo', 'Shared Crowd Character', (50, 100))
    collection.transform_space = 'ORIGINAL'
    link(inp, 'Character Source', collection, 'Collection')
    # Existing rigged prototypes remain whole collections. Simple person
    # variants are separate children, with exactly one chosen at each point.
    link(inp, 'Pick Character', collection, 'Separate Children')
    collection.inputs['Reset Children'].default_value = False
    count = node('GeometryNodeAttributeDomainSize', 'Character Type Count', (50, -650))
    count.component = 'INSTANCES'
    link(collection, 'Instances', count, 'Geometry')
    maximum = math('SUBTRACT', 'Last Character Type', (250, -650))
    link(count, 'Instance Count', maximum, 0); maximum.inputs[1].default_value = 1
    variant = node('FunctionNodeRandomValue', 'Character Type', (450, -650))
    variant.data_type = 'INT'
    variant.inputs['Min'].default_value = 0
    variant.inputs['Seed'].default_value = 211
    link(maximum, 0, variant, 'Max')
    def random(name, variation, base, xy):
        n = node('FunctionNodeRandomValue', name, xy); n.data_type = 'FLOAT'
        n.inputs['Min'].default_value = -1; n.inputs['Max'].default_value = 1
        n.inputs['Seed'].default_value = 73 if name == 'Size Variation' else 137
        mul = math('MULTIPLY', name + ' Amount', (xy[0]+200, xy[1]))
        add = math('ADD', name + ' Base', (xy[0]+400, xy[1]))
        link(n, 'Value', mul, 0); link(inp, variation, mul, 1)
        link(mul, 0, add, 0)
        if base == 'Character Scale':
            add.inputs[1].default_value = 1
            scale = math('MULTIPLY', 'Character Size', (xy[0]+600, xy[1]))
            link(add, 0, scale, 0); link(inp, base, scale, 1)
            return scale
        link(inp, base, add, 1)
        return add
    size = random('Size Variation', 'Scale Variation', 'Character Scale', (-650, -250))
    facing = random('Facing Variation', 'Facing Variation', 'Facing Angle', (-650, -500))
    rotation = node('ShaderNodeCombineXYZ', 'Upright Facing', (50, -300))
    link(facing, 0, rotation, 'Z')
    instances = node('GeometryNodeInstanceOnPoints', 'Instance on Points', (350, 450))
    link(scatter, 'Points', instances, 'Points'); link(collection, 'Instances', instances, 'Instance')
    link(inp, 'Pick Character', instances, 'Pick Instance')
    link(variant, 'Value', instances, 'Instance Index')
    link(rotation, 'Vector', instances, 'Rotation'); link(size, 0, instances, 'Scale')
    # Export-only branch: samples the same fields without realizing characters.
    vertices = node('GeometryNodePointsToVertices', 'Export Placement Points', (350, -100))
    link(scatter, 'Points', vertices, 'Points')
    position = node('GeometryNodeInputPosition', 'Position', (300, -450))
    index = node('GeometryNodeInputIndex', 'Stable Point Index', (300, -600))
    previous, output = vertices, 'Mesh'
    for i, (name, kind, value, socket) in enumerate([
        ('cfl_agent_id', 'INT', index, 'Index'),
        ('cfl_agent_origin', 'FLOAT_VECTOR', position, 'Position'),
        ('cfl_agent_rotation', 'FLOAT_VECTOR', rotation, 'Vector'),
        ('cfl_agent_scale', 'FLOAT', size, 0),
        ('cfl_agent_variant', 'INT', variant, 'Value'),
    ]):
        store = node('GeometryNodeStoreNamedAttribute', name, (550+i*190, -800))
        store.data_type = kind; store.domain = 'POINT'; store.inputs['Name'].default_value = name
        link(previous, output, store, 'Geometry'); link(value, socket, store, 'Value')
        previous, output = store, 'Geometry'
    switch = node('GeometryNodeSwitch', 'Export Points / Viewport Instances', (900, 300))
    switch.input_type = 'GEOMETRY'
    link(inp, 'Points Only', switch, 'Switch')
    link(instances, 'Instances', switch, 'False'); link(previous, output, switch, 'True')
    link(switch, 'Output', out, 0)
    return group
