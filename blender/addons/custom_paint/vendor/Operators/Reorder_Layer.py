import bpy


class PAINTFILTER_OT_Reorder_Layer(bpy.types.Operator):
    """Reorder Layer"""

    bl_idname = "paint_filter.reorder_layer"
    bl_label = "Reorder Layer"
    bl_options = {"UNDO", "REGISTER"}

    direction: bpy.props.EnumProperty(
        items=[
            ("UP", "Up", "Up"),
            ("DOWN", "Down", "Down"),
        ]
    )

    def execute(self, context):
        data = context.scene.paint_filter
        if self.direction == "UP":
            if data.active - 1 >= 0:
                data.layers.move(data.active, data.active - 1)
                data.active -= 1
        if self.direction == "DOWN":
            if data.active + 1 < len(data.layers):
                data.layers.move(data.active, data.active + 1)
                data.active += 1
        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Reorder_Layer,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
