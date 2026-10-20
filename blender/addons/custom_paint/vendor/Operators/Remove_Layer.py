import bpy


class PAINTFILTER_OT_Remove_Layer(bpy.types.Operator):
    """Remove Layer"""

    bl_idname = "paint_filter.remove_layer"
    bl_label = "Remove Layer"
    bl_options = {"UNDO", "REGISTER"}

    def execute(self, context):
        data = context.scene.paint_filter
        data.remove_layer(context, data.active)
        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Remove_Layer,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
