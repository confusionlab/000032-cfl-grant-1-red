import bpy


class PAINTFILTER_MT_Load_Preset_Menu(bpy.types.Menu):
    bl_label = "Load Preset Menu"
    bl_idname = "PAINTFILTER_MT_Load_Preset_Menu"

    def draw(self, context):

        layout = self.layout

        layout.operator("paint_filter.save_preset", text="+ Save Preset", icon="PRESET_NEW")
        layout.separator()
        
        paint_filter = context.scene.paint_filter
        for name, path in paint_filter.get_preset_list(context).items():
            op = layout.operator("paint_filter.load_preset",text=name, icon="IMPORT")
            op.preset_path = path



class PAINTFILTER_MT_Menu(bpy.types.Menu):
    bl_label = "Menu"
    bl_idname = "PAINTFILTER_MT_Menu"

    def draw(self, context):



        layout = self.layout

        layout.menu("PAINTFILTER_MT_Load_Preset_Menu", text="Preset", icon="PRESET")

        
        


def register():
    bpy.utils.register_class(PAINTFILTER_MT_Load_Preset_Menu)
    bpy.utils.register_class(PAINTFILTER_MT_Menu)


def unregister():
    bpy.utils.unregister_class(PAINTFILTER_MT_Load_Preset_Menu)
    bpy.utils.unregister_class(PAINTFILTER_MT_Menu)


if __name__ == "__main__":
    register()
