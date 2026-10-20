"""Project-owned painter settings. Linked node implementation, inherited local values."""
import bpy, json, os, shutil, time, math
from contextlib import contextmanager
from pathlib import Path
from . import safety

PROJECT=Path(r'G:\My Drive\Projects\000032-cfl-grant-1-red\Main\Custom Paint')
CONFIG=PROJECT/'lookdev/paint_defaults.json'
_cache=None
_mtime=None
_batch_depth=0
_batch_write=False
_batch_scenes={}
_generation=0

def load(force=False):
    global _cache,_mtime
    if _batch_depth and _cache is not None:return _cache
    stamp=CONFIG.stat().st_mtime_ns
    if force or _cache is None or stamp!=_mtime:
        _cache=json.loads(CONFIG.read_text(encoding='utf8'));_mtime=stamp
    return _cache

def write(config):
    global _cache,_batch_write
    if _batch_depth:
        _cache=config;_batch_write=True;return
    config['revision']=config.get('revision',0)+1
    temporary=CONFIG.with_suffix('.tmp')
    if CONFIG.exists():shutil.copy2(CONFIG,CONFIG.with_suffix('.previous.json'))
    temporary.write_text(json.dumps(config,indent=2),encoding='utf8')
    os.replace(temporary,CONFIG)
    load(True)
    sync_all()


def _request_sync(scene):
    if _batch_depth:_batch_scenes[scene.as_pointer()]=scene
    else:sync_scene(scene)


@contextmanager
def batch():
    """Coalesce validated API edits into one disk write and one sync per scene."""
    global _batch_depth,_batch_write
    _batch_depth+=1
    try:yield
    finally:
        _batch_depth-=1
        if not _batch_depth:
            scenes=list(_batch_scenes.values());_batch_scenes.clear()
            if _batch_write:
                _batch_write=False;write(_cache)
            else:
                for scene in scenes:
                    try:sync_scene(scene)
                    except ReferenceError:pass

def profile(layer):
    return layer.effect_object.get('cfl_paint_profile','background' if layer.effect_object.get('cfl_paint_role')=='Background' else 'foreground')

def local_values(owner):
    return json.loads(owner.get('cfl_paint_overrides','{}'))

def effective(scene,layer):
    config=load()
    values=dict(config['global'])
    values.update(config['profiles'].get(profile(layer),{}))
    values.update(local_values(scene))
    values.update(local_values(layer.effect_object))
    return {k:safety.bounded(k,v) for k,v in values.items()}

def source(scene,layer,key):
    if key in local_values(layer.effect_object):return 'Layer'
    if key in local_values(scene):return 'Scene'
    if key in load()['profiles'].get(profile(layer),{}):return profile(layer).title()
    return 'Global'

def same(a,b):
    if isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
        return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-7)
    return a==b

def _validate(key,value):
    safety.validate(key,value)
    if key not in load()['global']:raise KeyError('Unknown paint setting: '+key)
    # Socket metadata is the contract; Blender performs final numeric/range validation.
    if not isinstance(value,(bool,int,float,str,list,tuple)):raise TypeError('Expected a scalar or numeric array')


def _edited(scope,owner,key):
    global _generation
    from . import updates
    if not updates._flushing:updates.cancel(scope,owner,key)
    _generation+=1

def set_global(key,value):
    _validate(key,value);config=load(True)
    _edited('GLOBAL',0,key)
    if same(config['global'][key],value):return
    config['global'][key]=value;write(config)

def set_profile(name,key,value=None):
    if value is not None:_validate(key,value)
    _edited('PROFILE',name,key)
    config=load(True);values=config['profiles'].setdefault(name,{})
    if value is None and key not in values:return
    if key in values and value is not None and same(values[key],value):return
    if value is None:values.pop(key,None)
    else:values[key]=value
    write(config)

def set_override(scene,layer,key,value=None,scope='LAYER'):
    if value is not None:_validate(key,value)
    owner=scene if scope=='SCENE' else layer.effect_object
    _edited(scope,owner.as_pointer(),key)
    values=local_values(owner)
    if value is None and key not in values:return
    if key in values and value is not None and same(values[key],value):return
    if value is None:values.pop(key,None)
    else:values[key]=value
    owner['cfl_paint_overrides']=json.dumps(values)
    _request_sync(scene)

def capture_layer(scene,layer):
    """Preserve deliberate edits made through the native modifier as local overrides."""
    mod=layer.get_modifier();base=effective(scene,layer);changed={}
    for socket in mod.node_group.interface.items_tree:
        if getattr(socket,'in_out',None)!='INPUT' or socket.name not in base:continue
        try:
            val=mod.properties.inputs[socket.identifier].get('value') if socket.socket_type=='NodeSocketMenu' else getattr(mod.properties.inputs,socket.identifier).value
            if val is None:continue
        except (AttributeError,KeyError):continue
        if not isinstance(val,(type(None),bool,int,float,str)):val=list(val)
        if not same(val,base[socket.name]):changed[socket.name]=safety.bounded(socket.name,val)
    if changed:
        values=local_values(layer.effect_object);values.update(changed)
        layer.effect_object['cfl_paint_overrides']=json.dumps(values)
        _request_sync(scene)
    return changed

_syncing=False

def sync_scene(scene):
    global _syncing
    if _syncing:return
    _syncing=True
    try:_sync_scene(scene)
    finally:_syncing=False

def _sync_scene(scene):
    if not hasattr(scene,'paint_filter') or not scene.paint_filter.layers:return
    from . import guides
    guide=guides.ensure_setup(scene) if 'Contour Guide' in load()['global'] else None
    for layer in scene.paint_filter.layers:
        if not layer.effect_object:continue
        mod=layer.get_modifier();values=effective(scene,layer);changed=False
        if guide:
            for socket in mod.node_group.interface.items_tree:
                if getattr(socket,'in_out',None)=='INPUT' and socket.name=='Contour Guide Object':
                    entry=getattr(mod.properties.inputs,socket.identifier,None)
                    if entry is not None and entry.value!=guide:
                        entry.value=guide
                        changed=True
                        mod.node_group.update_tag() # Rebuild ID dependencies for a newly bound guide.
        for socket in mod.node_group.interface.items_tree:
            if getattr(socket,'in_out',None)!='INPUT' or socket.name not in values:continue
            entry=getattr(mod.properties.inputs,socket.identifier,None)
            if entry is None:continue
            current=mod.properties.inputs.get(socket.identifier,{}).get('value') if socket.socket_type=='NodeSocketMenu' else entry.value
            if not isinstance(current,(type(None),bool,int,float,str)):current=list(current)
            if not same(current,values[socket.name]):
                if socket.socket_type=='NodeSocketMenu':mod.properties.inputs[socket.identifier]['value']=values[socket.name]
                else:entry.value=values[socket.name]
                changed=True
        depth=layer.effect_object.modifiers.get('Paint Layer Depth')
        if depth and depth.node_group:
            for socket in depth.node_group.interface.items_tree:
                if getattr(socket,'in_out',None)=='INPUT' and socket.name=='Camera':
                    entry=depth.properties.inputs[socket.identifier]
                    if entry.get('value')!=scene.camera:entry['value']=scene.camera;changed=True
        if changed:layer.effect_object.update_tag()
    from . import screen
    screen.bind_scene(scene)
    if scene.get('cfl_paint_defaults_revision')!=load()['revision']:scene['cfl_paint_defaults_revision']=load()['revision']

def sync_all():
    for scene in bpy.data.scenes:
        if not scene.library and scene.get('cfl_paint_registry_version'):sync_scene(scene)
