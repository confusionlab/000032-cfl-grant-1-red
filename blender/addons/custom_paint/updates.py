"""Stage panel edits; commit once after a pause or an explicit Apply."""
import bpy,time
from . import settings

SETTLE_SECONDS=.35
_pending={}
_flushing=False
ERROR=''

def token(scene,layer,scope,key):
    owner={'GLOBAL':0,'PROFILE':settings.profile(layer),'SCENE':scene.as_pointer(),'LAYER':layer.effect_object.as_pointer()}[scope]
    return scope,owner,key

def values(scene,layer,scope):
    if scope=='GLOBAL':result=dict(settings.load()['global'])
    elif scope=='PROFILE':result=dict(settings.load()['profiles'].get(settings.profile(layer),{}))
    else:result=settings.local_values(scene if scope=='SCENE' else layer.effect_object)
    for entry in _pending.values():
        if entry['token']==token(scene,layer,scope,entry['key']):
            if entry['value'] is None:result.pop(entry['key'],None)
            else:result[entry['key']]=entry['value']
    return result

def count():return len(_pending)

def cancel(scope,owner,key):_pending.pop((scope,owner,key),None)

def queue(scene,layer,key,value,scope='LAYER'):
    if value is not None:settings._validate(key,value)
    elif scope=='GLOBAL':raise ValueError('Project defaults cannot inherit')
    key_token=token(scene,layer,scope,key)
    _pending[key_token]={'token':key_token,'scene':scene,'host':layer.effect_object,'profile':settings.profile(layer),'scope':scope,'key':key,'value':value,'time':time.monotonic()}
    schedule()

def schedule():
    if _pending and not bpy.app.timers.is_registered(tick):bpy.app.timers.register(tick,first_interval=SETTLE_SECONDS)

def eligible(entry):
    return mode(entry)!='MANUAL' and time.monotonic()-entry['time']>=SETTLE_SECONDS

def mode(entry):
    try:return getattr(entry['scene'],'custom_paint_update_mode','SETTLED')
    except ReferenceError:return 'SETTLED'

def resolve(entry):
    if entry['scope'] in {'GLOBAL','PROFILE'}:return None
    try:
        scene=entry['scene']
        if scene.name not in bpy.data.scenes:return False
        if entry['scope']=='SCENE':return None
        return next((layer for layer in scene.paint_filter.layers if layer.effect_object==entry['host']),False)
    except ReferenceError:return False

def flush(automatic=False):
    global _flushing,ERROR
    if _flushing:return 0
    for key,entry in list(_pending.items()):
        if resolve(entry) is False:_pending.pop(key,None)
    entries=[entry for entry in _pending.values() if not automatic or eligible(entry)]
    if not entries:return 0
    # Validate the entire edit set before committing any values.
    for entry in entries:
        if entry['value'] is not None:settings._validate(entry['key'],entry['value'])
    _flushing=True
    try:
        with settings.batch():
            for e in entries:
                if e['scope']=='GLOBAL':settings.set_global(e['key'],e['value'])
                elif e['scope']=='PROFILE':settings.set_profile(e['profile'],e['key'],e['value'])
                else:settings.set_override(e['scene'],resolve(e),e['key'],e['value'],e['scope'])
        for e in entries:_pending.pop(e['token'],None)
        ERROR='';return len(entries)
    finally:_flushing=False

def discard():
    _pending.clear()

def tick():
    global ERROR
    try:
        if not _pending:return None
        from . import interaction
        if bpy.context.window_manager.is_interface_locked or interaction.is_transforming() or interaction.is_paused():return .15
        if any(eligible(e) for e in _pending.values()):
            # A normal undoable operator commits a whole slider gesture.
            bpy.ops.custom_paint.apply_pending(automatic=True)
        if not _pending or all(mode(e)=='MANUAL' for e in _pending.values()):return None
    except (ReferenceError,RuntimeError,ValueError,KeyError) as ex:
        ERROR=str(ex);print('Custom Paint pending edits:',ex);return None
    return .1

def stop():
    if bpy.app.timers.is_registered(tick):bpy.app.timers.unregister(tick)

