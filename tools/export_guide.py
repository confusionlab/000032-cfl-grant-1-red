"""Export scene information used by the paint engine, never rendered paint."""
import json
from pathlib import Path
import numpy as np


def export_guide(scene, out):
    guide=scene['cfl_contour_guide'].data
    rotation=np.array(scene.camera.matrix_world.to_3x3().normalized(),np.float32)
    def attr(name,width=1):
        a=guide.attributes[name];v=np.empty(len(a.data)*width,np.float32)
        a.data.foreach_get('vector' if width==3 else 'value',v)
        return v.reshape(-1,width)
    size=[int(guide.attributes['cfl_guide_width'].data[0].value),int(guide.attributes['cfl_guide_height'].data[0].value)]
    tangent=attr('cfl_contour_tangent',3)@rotation
    outward=attr('cfl_contour_outward',3)@rotation
    surface=attr('cfl_surface_tangent',3)@rotation
    arrays={'contour':np.concatenate([tangent[:,:2],attr('cfl_contour_distance'),attr('cfl_surface_certainty')],axis=1),
            'actor':np.concatenate([outward[:,:2],attr('cfl_actor_distance'),np.zeros((len(outward),1))],axis=1),
            'surface':np.concatenate([surface[:,:2],attr('cfl_surface_certainty'),attr('cfl_visible_depth')],axis=1)}
    meta={'width':size[0],'height':size[1],'overscan':[-.1,1.1],'frame':scene.frame_current}
    for name,v in arrays.items():
        file='guide-'+name+'.bin';v.astype(np.float32).tofile(Path(out)/file);meta[name]=file
    (Path(out)/'guide.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    return meta


if __name__=='__main__':
    import bpy,sys
    root=Path(__file__).resolve().parents[1]
    from bl_ext.user_default.custom_paint import guides,settings,roi
    bpy.ops.wm.open_mainfile(filepath=str(root/'local/blender-source.blend'),load_ui=False)
    s=bpy.context.scene;roi.set_region(s,(0,0,1,1),False);settings.sync_scene(s);guides.ensure_current(s);guides.unregister()
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from render_context import use_render_branches
    use_render_branches(bpy)
    print('GUIDE_EXPORT',export_guide(s,root/'public/shot'),flush=True)
    records={}
    for l in s.paint_filter.layers:
        m=l.get_modifier();values=settings.effective(s,l)
        sock=next(x for x in m.node_group.interface.items_tree if x.name=='Viewport Density' and x.in_out=='INPUT')
        m.properties.inputs[sock.identifier]['value']=values['Render Density'];m.show_viewport=True;l.effect_object.update_tag()
    bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
    for l in s.paint_filter.layers:
        mesh=l.effect_object.evaluated_get(dg).data
        def values(name):
            a=mesh.attributes[name];w=3 if a.data_type=='FLOAT_VECTOR' else 1;v=np.empty(len(a.data)*w,np.int32 if a.data_type=='INT' else np.float32);a.data.foreach_get('vector' if w==3 else 'value',v);return v.reshape(-1,w)
        ids=values('Stroke ID')[:,0];unique,first,counts=np.unique(ids,return_index=True,return_counts=True)
        fields={k:values(k) for k in ['cfl_selected_seed','cfl_seed_metric','cfl_screen_length','cfl_screen_width','cfl_screen_angle','cfl_feature_weight','cfl_feature_axis','cfl_coverage_pass']}
        metric=values('cfl_screen_metric')
        records[l.name]=[{'id':int(ids[i]) & 0xffffffff,'path':metric[i+2:i+c:5,:2].tolist(),**{k:v[i].tolist() for k,v in fields.items()}} for i,c in zip(first,counts)]
    (root/'local/native-states.json').write_text(json.dumps(records),encoding='utf-8')
