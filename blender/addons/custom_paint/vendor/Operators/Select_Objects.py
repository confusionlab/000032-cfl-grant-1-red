import bpy


class PAINTFILTER_OT_Select_Objects(bpy.types.Operator):
    """Select Objects"""

    bl_idname = "paint_filter.select_objects"
    bl_label = "Select Objects"
    bl_options = {"UNDO", "REGISTER"}

    index: bpy.props.IntProperty()

    def execute(self, context):
        data = context.scene.paint_filter
        layer = data.layers[self.index]
        for obj in layer.collection.objects:
            obj.select_set(True)
            context.view_layer.objects.active = obj
        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Select_Objects,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
