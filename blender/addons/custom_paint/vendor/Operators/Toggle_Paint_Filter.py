import bpy


class PAINTFILTER_OT_Toggle_Paint_Filter(bpy.types.Operator):
    """Toggle Paint Filter"""

    bl_idname = "paint_filter.toggle_paint_filter"
    bl_label = "Toggle Paint Filter"
    bl_options = {"UNDO", "REGISTER"}

    def execute(self, context):
        data = context.scene.paint_filter

        state = data.get_paint_filter_status()
        data.set_modifier_state(not state)


        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Toggle_Paint_Filter,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
