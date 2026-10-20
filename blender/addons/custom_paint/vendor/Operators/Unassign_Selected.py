import bpy


class PAINTFILTER_OT_Unassign_Selected(bpy.types.Operator):
    """Unassign Selected"""

    bl_idname = "paint_filter.unassign_selected"
    bl_label = "Assign Selected"
    bl_options = {"UNDO", "REGISTER"}

    def execute(self, context):
        data = context.scene.paint_filter

        for obj in context.selected_objects:

            data.unassign_object(context, obj, data.active)
        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Unassign_Selected,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
