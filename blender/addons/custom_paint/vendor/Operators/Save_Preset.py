import bpy


class PAINTFILTER_OT_Save_Preset(bpy.types.Operator):
    """Save Preset"""

    bl_idname = "paint_filter.save_preset"
    bl_label = "Save Preset"
    bl_options = {"UNDO", "REGISTER"}

    preset_name: bpy.props.StringProperty(default="Name Preset", name="Preset Name")

    @classmethod
    def poll(cls, context):
        data = context.scene.paint_filter
        index = data.active

        return index >= 0 and len(data.layers) > index

    def execute(self, context):
        data = context.scene.paint_filter

        effect_object = context.object
        selected_index = data.get_effect_object_index(effect_object)

        if selected_index >= 0:
            data.active = selected_index

        data.save_preset(context, data.active, self.preset_name)
        
            
        return {"FINISHED"}
    

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


classes = [
    PAINTFILTER_OT_Save_Preset,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
