"""Run in Blender: --python this.py -- --blend scene.blend --output scene.mesh.json."""
import argparse,json,sys
from pathlib import Path
import bpy
from mathutils import Vector

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--blend',required=True);p.add_argument('--output',required=True);p.add_argument('--include-hidden',action='store_true');p.add_argument('--overwrite',action='store_true');a=p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    out=Path(a.output)
    if out.exists() and not a.overwrite:raise FileExistsError(out)
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()));scene=bpy.context.scene;scale=scene.unit_settings.scale_length
    visible=set()
    def visit(collection,hidden=False):
        hidden=hidden or collection.hide_render or collection.name.startswith(('90_','92_'))
        if a.include_hidden or not hidden:visible.update(o.name for o in collection.objects)
        for child in collection.children:visit(child,hidden)
    visit(scene.collection)
    objects=[];excluded=[];removed=0
    for o in scene.objects:
        if not a.include_hidden and (o.name not in visible or o.hide_render):continue
        if o.type!='MESH':
            if o.type not in ['LIGHT','CAMERA','EMPTY']:excluded.append({'name':o.name,'type':o.type})
            continue
        me=o.data;me.update();adj={}
        for f in me.polygons:
            for edge in f.edge_keys:adj.setdefault(tuple(sorted(edge)),[]).append(f.index)
        hidden={e for e,fs in adj.items() if len(fs)==2 and me.polygons[fs[0]].material_index==me.polygons[fs[1]].material_index and me.polygons[fs[0]].normal.dot(me.polygons[fs[1]].normal)>.99999}
        verts=[list((o.matrix_world@v.co)*scale) for v in me.vertices];materials={}
        for f in me.polygons:
            indices=list(f.vertices)
            if len(set(indices))!=len(indices) or f.area*scale*scale<1e-12:removed+=1;continue
            materials.setdefault(f.material_index,[]).append(indices)
        metadata={k:o[k] for k in ['source','source_id','height_m','min_height_m','height_method'] if k in o}
        for mi,faces in materials.items():
            m=me.materials[mi] if mi<len(me.materials) else None
            objects.append({'name':o.name if len(materials)==1 else o.name+'__material_'+str(mi),'source_object_name':o.name,'collection':o.users_collection[0].name if o.users_collection else 'Geometry','vertices':verts,'faces':faces,'coplanar_edges':[[tuple(sorted((face[i],face[(i+1)%len(face)]))) in hidden for i in range(len(face))] for face in faces],'material':m.name if m else 'default','color':list(m.diffuse_color[:3]) if m else [.8,.8,.8],'building':bool(o.get('building_record',False)),'metadata':metadata})
    if not objects:raise ValueError('No visible mesh geometry to export')
    cam=scene.camera
    if cam:
        camera={'eye':list(cam.matrix_world.translation*scale),'target':list((cam.matrix_world.translation+cam.matrix_world.to_quaternion()@Vector((0,0,-1))*100)*scale),'up':list(cam.matrix_world.to_quaternion()@Vector((0,1,0))),'height':(cam.data.ortho_scale if cam.data.type=='ORTHO' else 2000)*scale*scene.render.resolution_y/scene.render.resolution_x,'aspect':scene.render.resolution_x/scene.render.resolution_y}
    else:
        allverts=[v for o in objects for v in o['vertices']];lo=Vector([min(v[i] for v in allverts) for i in range(3)]);hi=Vector([max(v[i] for v in allverts) for i in range(3)]);center=(lo+hi)/2;span=max((hi-lo).length,1)
        camera={'eye':list(center+Vector((span,-span,span))),'target':list(center),'up':[0,0,1],'height':span*1.3,'aspect':1.3}
    data={'schema_version':1,'units':'metres','objects':objects,'camera':camera,'excluded_non_mesh_objects':excluded,'removed_degenerate_faces':removed};out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8');print(json.dumps({'objects':len(objects),'removed_degenerate_faces':removed,'excluded_non_mesh_objects':excluded},ensure_ascii=True))

if __name__=='__main__':main()
