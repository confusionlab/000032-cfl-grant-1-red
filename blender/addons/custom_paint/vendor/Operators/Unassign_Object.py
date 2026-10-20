import bpy


class PAINTFILTER_OT_Unassign_Object(bpy.types.Operator):
    """Unassign Object"""

    bl_idname = "paint_filter.unassign_object"
    bl_label = "Unassign Object"
    bl_options = {"UNDO", "REGISTER"}

    def execute(self, context):
        data = context.scene.paint_filter

        if context.paint_filter_object:
            data.unassign_object(context, context.paint_filter_object, data.active)

        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Unassign_Object,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
