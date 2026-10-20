import bpy
import mathutils


class PAINTFILTER_OT_Add_Layer(bpy.types.Operator):
    """Add Layer"""

    bl_idname = "paint_filter.add_layer"
    bl_label = "Add Layer"
    bl_options = {"UNDO", "REGISTER"}

    layer_name: bpy.props.StringProperty(name="Layer Name", default="Layer")
    add_selected: bpy.props.BoolProperty(
        default=True, name="Add Selected Object To Layer"
    )
    create_camera_at_current_view: bpy.props.BoolProperty(
        default=False, name="Create Camera At Current View"
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "layer_name")
        layout.prop(self, "add_selected")
        layout.prop(self, "create_camera_at_current_view")

    def invoke(self, context, event):
        if context.space_data.region_3d.view_perspective == "ORTHO":
            context.space_data.region_3d.view_perspective = "PERSP"
            context.space_data.region_3d.update()
            self.view_matrix = context.space_data.region_3d.view_matrix.copy()
            context.space_data.region_3d.view_perspective = "ORTHO"
            context.space_data.region_3d.update()
            self.view_perspective = context.space_data.region_3d.view_perspective

            context.space_data.region_3d.view_camera_zoom = 0
            context.space_data.region_3d.view_camera_offset = (0, 0)

        else:
            self.view_matrix = context.space_data.region_3d.view_matrix.copy()
            self.view_perspective = context.space_data.region_3d.view_perspective

            context.space_data.region_3d.view_camera_zoom = 0
            context.space_data.region_3d.view_camera_offset = (0, 0)

        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        data = context.scene.paint_filter

        selected_objects = context.selected_objects

        if not data.addon_collection:
            data.init_layer(context)

        layer = data.add_layer(context, self.layer_name)

        if self.add_selected:
            for obj in selected_objects:
                if obj.type == "MESH":
                    data.assign_object(context, obj, len(data.layers) - 1)
        if self.create_camera_at_current_view:
            cam = bpy.data.cameras.new("CAMERA_" + self.layer_name)
            obj = bpy.data.objects.new("CAMERA_" + self.layer_name, cam)
            context.collection.objects.link(obj)

            if self.view_perspective == "PERSP":
                obj.data.type = "PERSP"
            if self.view_perspective == "ORTHO":
                obj.data.type = "ORTHO"

            if obj:
                context.scene.camera = obj

                obj.data.lens = context.space_data.lens
                obj.matrix_world = self.view_matrix
                obj.matrix_world.invert()
                obj.data.clip_start = context.space_data.clip_start
                obj.data.clip_end = context.space_data.clip_end

                rotationMAT = mathutils.Euler(obj.rotation_euler).to_matrix()
                rotationMAT.invert()
                obj.location = obj.location

                context.space_data.region_3d.view_perspective = "CAMERA"

        return {"FINISHED"}


classes = [
    PAINTFILTER_OT_Add_Layer,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
