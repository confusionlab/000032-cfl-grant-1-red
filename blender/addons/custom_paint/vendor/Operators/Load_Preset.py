import bpy


class PAINTFILTER_OT_Load_Preset(bpy.types.Operator):
    """Load This Preset, Click to Load, Shift Alt Click to Remove Preset, Shift Click to Rename Preset, Remove and Rename Cannot be Undone"""

    bl_idname = "paint_filter.load_preset"
    bl_label = "Load Preset"
    bl_options = {"UNDO"}

    preset_path: bpy.props.StringProperty(name="Preset Path")
    
    new_preset_name: bpy.props.StringProperty(name="New Preset Name")

    mode:bpy.props.EnumProperty(items=[("LOAD", "Load", "Load"), ("REMOVE", "Remove", "Remove"), ("RENAME", "Rename", "Rename")])


    def draw(self, context):
        layout = self.layout

        layout.prop(self, "new_preset_name")


    def invoke(self, context, event):
        
        self.mode = "LOAD"

        if event.shift and event.alt:
            self.mode = "REMOVE"
            return context.window_manager.invoke_confirm(self, event, title="Are You Sure You Want to Remove Preset? This Action Cannot be Undone",icon="WARNING")

            # return self.execute(context)

        if event.shift:
            self.mode = "RENAME"
            return context.window_manager.invoke_props_dialog(self)


        return self.execute(context)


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
        else:
            data.active = data.active

        if self.mode == "LOAD":
            data.load_preset(context, data.active, self.preset_path)
        if self.mode == "REMOVE":
            data.remove_preset(context, self.preset_path)
        if self.mode == "RENAME":
            data.rename_preset(context, self.preset_path, self.new_preset_name)

        for area in context.screen.areas:
            if area.type == "PROPERTIES" and context.object.type == "MESH":
                pass
                try:
                    area.spaces.active.context = "MODIFIER"  # 'VIEW_LAYER', 'SCENE' etc.
                except TypeError:
                    pass
                break  # OPTIONAL

        

        for area in context.screen.areas:
            area.tag_redraw()
            
        return {"FINISHED"}
    



classes = [
    PAINTFILTER_OT_Load_Preset,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
