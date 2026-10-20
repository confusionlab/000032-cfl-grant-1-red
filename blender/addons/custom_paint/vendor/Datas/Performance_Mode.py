import bpy
from bpy.app.handlers import persistent
from threading import Timer

timer = None
paint_filter_state = False
performance_mode = False

    # def set_modifier_state(self, state):
    #     for layer in self.layers:
    #         if layer.effect_object:
    #             for mod in layer.effect_object.modifiers:
    #                 mod.show_viewport = state

@persistent
def detect_camera_movement(scene, depsgraph):
    global timer
    global performance_mode

    if not scene.paint_filter.performance_mode:
        return

    for update in depsgraph.updates:
        if update.is_updated_transform and update.id.original == scene.camera:
            # if scene.paint_filter.addon_collection:
            #     scene.paint_filter.addon_collection.hide_viewport = True
            

            # paint_filter_state = scene.paint_filter.get_paint_filter_status()

            if not performance_mode:
                performance_mode = True
                scene.paint_filter.enter_performance_state()

                if timer is not None:
                    timer.cancel()

                timer = Timer(0.5, delay_visibility_on, args=[scene])
                timer.start()

def delay_visibility_on(scene):
    global timer
    global performance_mode
    timer = None

    # if scene.paintit_manual_toggle:
    # if scene.paint_filter.addon_collection:
    #     scene.paint_filter.addon_collection.hide_viewport = False

    # if not paint_filter_state:
    if performance_mode:
        performance_mode = False
        scene.paint_filter.exit_performance_state()

def register():
    bpy.app.handlers.depsgraph_update_post.append(detect_camera_movement)

def unregister():
    global timer

    if timer is not None:
        timer.cancel()

    bpy.app.handlers.depsgraph_update_post.remove(detect_camera_movement)
