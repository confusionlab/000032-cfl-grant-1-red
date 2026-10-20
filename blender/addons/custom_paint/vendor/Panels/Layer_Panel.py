import bpy


class PAINTFILTER_PT_Layer_Panel(bpy.types.Panel):
    """Live Paint Filter Panel"""

    bl_label = "Advanced Layer Management"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Paint Tools"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        data = context.scene.paint_filter
        data.draw_panel(context, layout)


classes = [PAINTFILTER_PT_Layer_Panel]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
