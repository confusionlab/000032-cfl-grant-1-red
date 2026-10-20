import bpy


class PAINTFILTER_OT_Reset(bpy.types.Operator):
    """Reset Scene and Remove All Paint Filter"""

    bl_idname = "paint_filter.reset"
    bl_label = "Reset Paint Filter"
    bl_options = {"UNDO", "REGISTER"}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event, title="Are You Sure You Want to Reset Paint Filter?",icon="WARNING")

    def execute(self, context):
        data = context.scene.paint_filter
        data.reset(context)
        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Reset,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
