import bpy


class PAINTFILTER_OT_Select_Filter(bpy.types.Operator):
    """Select Filter"""

    bl_idname = "paint_filter.select_filter"
    bl_label = "Select Filter"
    bl_options = {"UNDO", "REGISTER"}

    index: bpy.props.IntProperty()

    def execute(self, context):
        data = context.scene.paint_filter
        layer = data.layers[self.index]
        context.scene.paint_filter.active = self.index
        effect_object = layer.effect_object
        # effect_object.select_set(True)
        # context.view_layer.objects.active = effect_object

        for area in context.screen.areas:
            if area.type == "PROPERTIES" and context.object.type == "MESH":
                pass
                try:
                    area.spaces.active.context = "MODIFIER"  # 'VIEW_LAYER', 'SCENE' etc.
                except TypeError:
                    pass
                break  # OPTIONAL

        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Select_Filter,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
