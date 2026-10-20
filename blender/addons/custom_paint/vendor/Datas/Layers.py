import bpy
import re
from .. import Utility
import os
import json
import idprop


# CFL Blender 5.2 compatibility: preserve vendor socket identifiers and preset format.
def _input_keys(mod):
    if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
        return [k for k, v in mod.properties.inputs.items() if "value" in v]
    return list(mod.keys())

def _input_get(mod, key):
    if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
        return mod.properties.inputs[key]["value"]
    return mod[key]

def _input_set(mod, key, value):
    if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
        if key in mod.properties.inputs:
            mod.properties.inputs[key]["value"] = value
    else:
        mod[key] = value

class Duplicates_Renamer:
    def __init__(self):
        self.original_name = None
        self.base_name = None
        self.suffix = None
        self.final_name = None

    def parse_name(self, name):
        pattern = re.compile(r"(.)(\.\d+$)")

        self.original_name = name
        self.base_name = pattern.sub(r"\1", self.original_name)
        self.suffix_number = pattern.sub(r"\2", self.original_name)

    def get_number_suffix(self, count, padding=3, separator="."):
        padded_number = str(count).zfill(padding)
        number_suffix = separator + str(padded_number)
        return number_suffix

    def check_number(self, count, list):
        number_suffix = self.get_number_suffix(count)

        final_name = self.base_name + number_suffix

        if final_name in list:
            self.check_number(count + 1, list)

        else:
            self.final_name = final_name

    #
    def check_and_rename_duplicates(self, name, list):
        self.parse_name(name)

        if name in list:
            self.check_number(1, list)
            return self.final_name

        else:
            return name


def update_name(self, context):
    names = [layer.name for layer in context.scene.paint_filter.layers if layer != self]
    if self.name in names:
        duplicate_renamer = Duplicates_Renamer()
        new_name = duplicate_renamer.check_and_rename_duplicates(self.name, names)
        self.name = new_name

    if self.collection:
        self.collection.name = self.name
    if self.effect_object:
        self.effect_object.name = self.name + "_PAINTFILTER_LAYER"


def update_index(self, context):
    if self.active >= 0 and len(self.layers) > self.active:


        for obj in context.selected_objects:
            obj.select_set(False)

        layer = self.layers[self.active]

        layer.effect_object.select_set(True)
        context.view_layer.objects.active = layer.effect_object

        for area in (context.screen.areas if context.screen else []):
            if area.type == "PROPERTIES" and context.object.type == "MESH":
                pass
                try:
                    area.spaces.active.context = "MODIFIER"  # 'VIEW_LAYER', 'SCENE' etc.
                except TypeError:
                    pass
                break  # OPTIONAL

    # Refresh fixed-scope editors immediately when the layer list selection changes.
    from ... import ui
    ui.refresh(context.scene)


def find_layer_collection(layer_collection, collection):
    """Recursively search for LayerCollection that wraps the given Collection"""


    if layer_collection.collection == collection:
        return layer_collection
    for child in layer_collection.children:
        found = find_layer_collection(child, collection)
        if found:
            return found
    return None

class PaintFilterLayers(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(default="Layer", update=update_name)
    collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    effect_object: bpy.props.PointerProperty(type=bpy.types.Object)

    performance_mode_visibility: bpy.props.BoolProperty()

    def get_modifier(self):
        return self.effect_object.modifiers[0]

    def draw_list_item(self, context, layout, index):

        if len(self.effect_object.modifiers) > 0:
            mod = self.effect_object.modifiers[0]
            row = layout.row(align=True)
            row.prop(mod, "show_viewport", text="")
            row.prop(mod, "show_render", text="")
            # op = layout.operator(
            #     "paint_filter.select_objects",
            #     text="",
            #     icon="OBJECT_DATAMODE",
            # )
            # op.index = index

            row.prop(self, "name", text="", emboss=False, icon="BRUSHES_ALL")

            layer_collection = find_layer_collection(context.view_layer.layer_collection, self.collection)
            row.prop(layer_collection, "holdout", text="")
            # row.prop(self.collection, "name", text="", emboss=False, icon="BRUSHES_ALL")

            # op = layout.operator(
            #     "paint_filter.select_filter",
            #     text="",
            #     icon="PROPERTIES",
            # )
            # op.index = index


class PaintFilterMain(bpy.types.PropertyGroup):
    layers: bpy.props.CollectionProperty(type=PaintFilterLayers)
    active: bpy.props.IntProperty(update=update_index)
    addon_collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    main_collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    effect_collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    layers_collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    show_object_list: bpy.props.BoolProperty(default=False)
    show_nodes_properties: bpy.props.BoolProperty(default=False)

    paint_filter_node: bpy.props.PointerProperty(
        type=bpy.types.GeometryNodeTree, name="Paint Filter Node"
    )
    performance_mode: bpy.props.BoolProperty(default=True, description="Disable Filter when Moving Camera, Only Works when Viewing Through Scene Camera")

    def get_effect_object_index(self, obj):
        for index, layer in enumerate(self.layers):
            if layer.effect_object == obj:
                return index
        return -1


    def draw_nodes_properties(self, index, layout):
        mod = self.get_modifier_by_index(index)

        for prop in _input_keys(mod):
            layout.prop(mod, '["' + prop + '"]')

    def append_geometry_node(self, path, name):
        with bpy.data.libraries.load(path, link=True, relative=True) as (data_from, data_to):
            data_to.node_groups.append(name)

        node_groups = []
        for node_group in data_to.node_groups:
            return node_group
            break

    def reset(self, context):
        if self.effect_collection:
            for obj in self.effect_collection.objects:
                bpy.data.objects.remove(obj)
        if self.addon_collection:
            for col in self.addon_collection.children_recursive:
                bpy.data.collections.remove(col)
            bpy.data.collections.remove(self.addon_collection)
        self.layers.clear()

    def create_effect_object(self, context, name):
        mesh = bpy.data.meshes.new("PAINTFILTER")
        obj = bpy.data.objects.new(name, mesh)
        self.effect_collection.objects.link(obj)
        # obj.hide_select = True
        obj.lock_location[0] = True
        obj.lock_location[1] = True
        obj.lock_location[2] = True
        obj.lock_rotation[0] = True
        obj.lock_rotation[1] = True
        obj.lock_rotation[2] = True
        obj.lock_rotation_w = True
        obj.lock_scale[0] = True
        obj.lock_scale[1] = True
        obj.lock_scale[2] = True
        return obj

    def get_modifier_by_index(self, index):
        layer = self.get_layer_by_index(index)
        return layer.get_modifier()

    def add_layer(self, context, name):
        data = context.scene.paint_filter

        # id = str(uuid.uuid4())
        id = name
        new_col = bpy.data.collections.new(id)
        new_col.color_tag = "COLOR_05"

        effect_object = self.create_effect_object(context, id)
        self.layers_collection.children.link(new_col)

        effect_object.visible_diffuse = False
        effect_object.visible_glossy = False
        effect_object.visible_transmission = False
        effect_object.visible_volume_scatter = False
        effect_object.visible_shadow = False


        new_layer = data.layers.add()
        new_layer.name = name
        new_layer.collection = new_col
        new_layer.effect_object = effect_object
        new_layer.effect_object.name = new_layer.name + "_PAINTFILTER_LAYER"
        mod = effect_object.modifiers.new(type="NODES", name="Paint Filter")
        mod.node_group = self.paint_filter_node
        _input_set(mod, "Input_2", new_col)
        _input_set(mod, "Socket_2", self.layers_collection)
        data.active = len(data.layers) - 1

        from ... import settings
        effect_object["cfl_paint_role"] = new_layer.name
        effect_object["cfl_paint_profile"] = "foreground"
        context.scene["cfl_paint_registry_version"] = 1
        settings.sync_scene(context.scene)
        return new_layer

    def assign_object(self, context, obj, index):
        if obj in list(self.effect_collection.objects):
            return
        if index >= 0 and len(self.layers) > index:
            layer = self.layers[index]
            if obj in list(layer.collection.objects):
                return
            layer.collection.objects.link(obj)




    def unassign_object(self, context, obj, index):
        if index >= 0 and len(self.layers) > index:
            layer = self.layers[index]
            if obj in list(layer.collection.objects):
                layer.collection.objects.unlink(obj)

    def remove_layer(self, context, index):
        data = context.scene.paint_filter
        if index >= 0 and len(data.layers) > index:
            layer = data.layers[index]
            bpy.data.objects.remove(layer.effect_object)
            bpy.data.collections.remove(layer.collection)
            data.layers.remove(index)
            if data.active > index:
                data.active -= 1



    def save_preset(self, context, index, preset_name):
        data = context.scene.paint_filter
        if index >= 0 and len(data.layers) > index:
            layer = data.layers[index]
            effect_object = layer.effect_object

            mod = effect_object.modifiers.get("Paint Filter")

            preset_file_name = preset_name + ".json"
            preset_data = {"Preset_Name": preset_name}

            if mod:

                data = {}

                for k in _input_keys(mod):

                    if k.endswith("_use_attribute") or k.endswith("_attribute_name"):
                        continue

                    # if k not in ["Input_2", "Socket_2", "Input_25"]:
 
                    val = _input_get(mod, k)


                    if isinstance(val, idprop.types.IDPropertyArray):
                        val = list(val)


                    if not isinstance(val, bpy.types.ID):
                        data[k] = val

                        # print(k, " ", val)

                preset_data["Data"] = data

                json_object = json.dumps(preset_data, indent=4)
                preset_directory = Utility.get_preset_filepath()
                preset_path = os.path.join(preset_directory, preset_file_name)
                with open(preset_path, "w") as outfile:
                    outfile.write(json_object)

    def load_preset(self, context, index, path):
        

        if os.path.isfile(path):

            data = context.scene.paint_filter


            preset_data = {}

            with open(path, 'r') as file:
                json_data = json.load(file)
                name = json_data.get("Preset_Name")
                preset_data = json_data.get("Data")

            if preset_data is not None:
                layer = data.layers[index]
                effect_object = layer.effect_object
                mod = effect_object.modifiers.get("Paint Filter")


                if mod:
                    for key, val in preset_data.items():

                        if key.endswith("_use_attribute") or key.endswith("_attribute_name"):
                            continue

                        _input_set(mod, key, val)

                from ... import settings
                settings.capture_layer(context.scene, layer)

                if mod.show_viewport == True:
                    mod.show_viewport = False
                    mod.show_viewport = True


    def remove_preset(self, context, path):

        

        if os.path.isfile(path):

            if Utility.is_subpath(path, Utility.get_preset_filepath()):

                data = context.scene.paint_filter
                os.remove(path)

    def rename_preset(self, context, path, new_name):

        

        if os.path.isfile(path):

            preset_directory = Utility.get_preset_filepath()
            json_data = {}

            with open(path, 'r') as file:
                json_data = json.load(file)
                json_data["Preset_Name"] = new_name

                json_object = json.dumps(json_data, indent=4)
                

            self.remove_preset(context, path)

            preset_path = os.path.join(preset_directory, new_name)
            with open(preset_path, "w") as outfile:
                outfile.write(json_object)




            # if Utility.is_subpath(path, Utility.get_preset_filepath()):

            #     data = context.scene.paint_filter
            #     os.rename(os.path.join(Utility.get_preset_filepath(), pathlib.Path(path).stem))



    def get_preset_list(self, context):
        data = context.scene.paint_filter

        preset_directory = Utility.get_preset_filepath()
  
        preset_paths = os.listdir(preset_directory)
        preset_list = {}

        for preset_file_name in preset_paths:

            
            preset_path = os.path.join(preset_directory, preset_file_name)
            
            if os.path.isfile(preset_path):

                with open(preset_path, 'r') as file:
                    data = json.load(file)
                    name = data.get("Preset_Name")

                    if name is not None:
                        preset_list[name] = preset_path



        return preset_list




    def setup_scene(self, context):
        context.scene.eevee.use_raytracing = True
        context.scene.eevee.ray_tracing_options.resolution_scale = "1"
        context.scene.eevee.ray_tracing_options.screen_trace_quality = 1
        context.scene.eevee.taa_samples = 0
        context.scene.eevee.taa_render_samples = 256
        context.scene.eevee.use_overscan = True
        context.scene.eevee.overscan_size = 10

        context.scene.cycles.transparent_max_bounces = 1024
        context.scene.render.use_persistent_data = True

    def init_layer(self, context):
        if not self.addon_collection:
            asset_folder = str(
                Utility.get_asset_filepath()
            )


            asset_path = None

            for item in os.listdir(asset_folder):
                if item == "oil_paint.blend": 
                    asset_path = os.path.join(asset_folder, item)
                    break

            if asset_path is not None:
                if self.paint_filter_node is None:
                    node_group = self.append_geometry_node(
                        asset_path, "Live Paint Filter"
                    )
                    self.paint_filter_node = node_group
            else:
                raise Exception("Asset Blend File Not Found!")

        self.setup_scene(context)

        if not self.addon_collection:
            col = bpy.data.collections.new("Live Paint Filter Addon")
            col.color_tag = "COLOR_08"

            bpy.context.scene.collection.children.link(col)
            self.addon_collection = col

            col = bpy.data.collections.new("Live Paint Filters")
            col.color_tag = "COLOR_01"
            self.effect_collection = col
            self.addon_collection.children.link(col)

            col = bpy.data.collections.new("Live Paint Layers")
            col.color_tag = "COLOR_04"
            self.layers_collection = col
            self.addon_collection.children.link(col)

    def get_active_layer(self):
        if len(self.layers) > self.active and self.active >= 0:
            return self.layers[self.active]

    def get_layer_by_index(self, index):
        if len(self.layers) > index and index >= 0:
            return self.layers[index]

    def draw_object_list(self, context, layout, index):
        layer = self.get_layer_by_index(index)

        if layer:
            for obj in layer.collection.objects:
                row = layout.row(align=True)
                row.context_pointer_set("paint_filter_object", obj)
                row.operator("paint_filter.unassign_object", text="", icon="REMOVE")
                row.label(text=obj.name, icon="OBJECT_DATA")

    def collect_modifiers(self):

        modifiers = []

        for layer in self.layers:
            if layer.effect_object:
                for mod in layer.effect_object.modifiers:
                    modifiers.append(mod)

        return modifiers
        
    def get_paint_filter_status(self):
        status = all([mod.show_viewport for mod in self.collect_modifiers()])
        return status

    def set_modifier_state(self, state):
        for layer in self.layers:
            if layer.effect_object:
                for mod in layer.effect_object.modifiers:
                    mod.show_viewport = state

    def enter_performance_state(self):
        for layer in self.layers:
            if layer.effect_object:
                for mod in layer.effect_object.modifiers:
                    layer.performance_mode_visibility = mod.show_viewport
                    mod.show_viewport = False
                    break

    def exit_performance_state(self):
        for layer in self.layers:
            if layer.effect_object:
                for mod in layer.effect_object.modifiers:
                    mod.show_viewport = layer.performance_mode_visibility
                    break


    def draw_panel(self, context, layout):
        data = context.scene.paint_filter
        
        row = layout.row()
        row.template_list(
            "PAINTFILTER_UL_Layers",
            "",
            context.scene.paint_filter,
            "layers",
            context.scene.paint_filter,
            "active",
        )
        
        # layout.prop(self, "paint_filter_node")

        col = row.column(align=True)
        col.operator("paint_filter.add_layer", text="", icon="ADD")
        col.operator("paint_filter.remove_layer", text="", icon="REMOVE")
        col.separator()
        col.menu("PAINTFILTER_MT_Menu", text="", icon="DOWNARROW_HLT")
        col.separator()
        op = col.operator("paint_filter.reorder_layer", text="", icon="TRIA_UP")
        op.direction = "UP"
        op = col.operator("paint_filter.reorder_layer", text="", icon="TRIA_DOWN")
        op.direction = "DOWN"

        if self.addon_collection:
            # layout.prop(
            #     self.addon_collection,
            #     "hide_viewport",
            #     text="Use Paint Filter",
            #     icon="NONE",
            # )

            layout.operator("paint_filter.toggle_paint_filter", text="Use Paint Filter", depress = self.get_paint_filter_status(), icon="RESTRICT_VIEW_OFF")

            layout.prop(
                self,
                "performance_mode",
                text="Performance Mode",
                icon="TIME",
            )

        layout.operator("paint_filter.reset", text="Reset", icon="TRASH")

        if data.get_active_layer():
            row = layout.row(align=True)
            row.operator("paint_filter.assign_selected", text="Assign", icon="IMPORT")
            row.operator(
                "paint_filter.unassign_selected", text="Unassign", icon="EXPORT"
            )

            header, body = layout.panel_prop(self, "show_object_list")
            header.label(text="Assigned Objects")

            if body:
                self.draw_object_list(context, body, self.active)

            # header, body = layout.panel_prop(self, "show_nodes_properties")
            # header.label(text="Properties")
            # if body:
            #     self.draw_nodes_properties(data.active, body)


class PAINTFILTER_UL_Layers(bpy.types.UIList):
    def draw_item(
        self, context, layout, data, item, icon, active_data, active_propname, index
    ):
        item.draw_list_item(context, layout, index)


classes = [PaintFilterLayers, PaintFilterMain, PAINTFILTER_UL_Layers]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.Scene.paint_filter = bpy.props.PointerProperty(type=PaintFilterMain)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    del bpy.types.Scene.paint_filter


if __name__ == "__main__":
    register()
