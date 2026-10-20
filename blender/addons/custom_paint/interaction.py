"""Viewport-only fast transforms. Render visibility and density are never changed."""
import bpy
from bpy.app.handlers import persistent
_saved=[]
_scene=None

def is_transforming():
    window=bpy.context.window
    return bool(window and any(op.bl_idname.startswith('TRANSFORM_OT_') for op in window.modal_operators))

def is_paused(scene=None):
    return _scene is not None and (scene is None or _scene==scene)

def pause(scene):
    global _scene
    if _scene is not None:return
    _scene=scene
    for layer in scene.paint_filter.layers:
        if not layer.effect_object:continue
        mod=layer.get_modifier()
        if mod and mod.show_viewport:
            _saved.append((layer.effect_object,mod.name));mod.show_viewport=False

def resume():
    global _scene
    if _scene is None:return
    scene=_scene
    try:
        from . import guides
        # Update source-dependent guide while expensive paint geometry is still paused.
        guides.ensure_current(scene)
    finally:
        for obj,name in _saved:
            try:
                mod=obj.modifiers.get(name)
                if mod:mod.show_viewport=True
            except ReferenceError:pass
        _saved.clear();_scene=None

def tick():
    try:
        if bpy.context.window_manager.is_interface_locked:return .15
        scene=bpy.context.scene
        moving=bool(scene and scene.get('cfl_paint_registry_version') and scene.custom_paint_fast_transform and is_transforming())
        if moving:
            if _scene is not None and _scene!=scene:resume()
            pause(scene)
        else:resume()
    except (AttributeError,ReferenceError,RuntimeError) as ex:
        print('Custom Paint interaction:',ex)
        resume()
    return .15

@persistent
def preparing(*args):resume()

def register():
    bpy.types.Scene.custom_paint_fast_transform=bpy.props.BoolProperty(name='Fast object moves',description='Show source geometry during move, rotate or scale; rebuild paint after release. Render quality is unchanged.',default=True)
    bpy.app.handlers.save_pre.append(preparing)
    bpy.app.handlers.render_pre.append(preparing)
    bpy.app.timers.register(tick,first_interval=.15,persistent=True)

def unregister():
    if bpy.app.timers.is_registered(tick):bpy.app.timers.unregister(tick)
    resume()
    for handlers in [bpy.app.handlers.save_pre,bpy.app.handlers.render_pre]:
        if preparing in handlers:handlers.remove(preparing)
    del bpy.types.Scene.custom_paint_fast_transform
