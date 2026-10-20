import bpy
import uuid


class PAINTFILTER_OT_Init_Layers(bpy.types.Operator):
    """Initiat Layer"""

    bl_idname = "paint_filter.init_layer"
    bl_label = "Init Layer"
    bl_options = {"UNDO", "REGISTER"}

    def execute(self, context):
        data = context.scene.paint_filter
        data.init_layer(context)
        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Init_Layers,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
