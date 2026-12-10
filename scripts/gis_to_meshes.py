"""Prepared GIS polygons -> metre mesh JSON, with no Blender/bpy dependency."""
import argparse,json,math
from pathlib import Path
from direct_geometry import args,prepare,mesh

def main():
    p=argparse.ArgumentParser(description=__doc__);args(p);a=p.parse_args();out=Path(a.output)
    if out.exists() and not a.overwrite:raise FileExistsError(out)
    records,reference=prepare(a.input,a.coordinates,a.origin,a.default_building_height);objects=[]
    for r in records:
        v,f,hidden=mesh(r['polygon'],r['z'],r['top']);objects.append({'name':r['name'],'source_object_name':r['metadata']['source_id'],'collection':r['category'],'vertices':v,'faces':f,'coplanar_edges':hidden,'material':r['category']+('_placeholder' if r['building'] and 'placeholder' in r['metadata']['height_method'].lower() else ''),'color':r['color'],'building':r['building'],'metadata':r['metadata']})
    verts=[v for o in objects for v in o['vertices']];lo=[min(v[i] for v in verts) for i in range(3)];hi=[max(v[i] for v in verts) for i in range(3)];center=[(x+y)/2 for x,y in zip(lo,hi)];span=max(math.dist(lo,hi),1)
    data={'schema_version':1,'units':'metres','generator':'gis_to_meshes (standalone Python, no Blender)','georeference':reference,'objects':objects,'camera':{'eye':[center[0]+span,center[1]-span,center[2]+span],'target':center,'up':[0,0,1],'height':span*1.25,'aspect':1.3}}
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8');print(json.dumps({'objects':len(objects),'building_parts':sum(o['building'] for o in objects),'bbox_m':[lo,hi],'georeference':reference},ensure_ascii=True))

if __name__=='__main__':main()
