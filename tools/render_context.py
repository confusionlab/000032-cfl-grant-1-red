"""Evaluate render branches in an isolated export's viewport depsgraph.

Blender's evaluated_get() uses the viewport dependency graph. Merely assigning
render density does not select render-only subdivision/repair/shadow detail.
These in-memory substitutions must never be saved back to an artist's .blend.
"""
def use_render_branches(bpy):
    count=0
    for group in list(bpy.data.node_groups):
        switches=[n for n in group.nodes if n.bl_idname=='GeometryNodeIsViewport' and n.outputs[0].is_linked]
        if not switches:continue
        for n in switches:
            false=group.nodes.new('FunctionNodeBooleanMath');false.operation='AND'
            false.inputs[0].default_value=False;false.inputs[1].default_value=False
            false.label='Isolated export: render context'
            for link in list(n.outputs[0].links):group.links.new(false.outputs[0],link.to_socket)
            count+=1
        group.update_tag()
    for obj in bpy.context.scene.objects:obj.update_tag()
    bpy.context.view_layer.update()
    return count
