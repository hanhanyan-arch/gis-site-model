"""Write a metre/Z_UP COLLADA 1.4.1 file from export_blender_meshes.py JSON."""
import argparse,json,xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime,timezone

def convert(input_path,output_path,overwrite=False):
    output_path=Path(output_path)
    if output_path.exists() and not overwrite:raise FileExistsError(output_path)
    data=json.loads(Path(input_path).read_text(encoding='utf8'))
    if data.get('units','metres')!='metres':raise ValueError('Mesh cache must use metres')
    ns='http://www.collada.org/2005/11/COLLADASchema';ET.register_namespace('',ns)
    def el(parent,name,attrib=None,text=None):
        n=ET.SubElement(parent,'{'+ns+'}'+name,attrib or {})
        if text is not None:n.text=str(text)
        return n
    root=ET.Element('{'+ns+'}COLLADA',{'version':'1.4.1'});asset=el(root,'asset');now=datetime.now(timezone.utc).isoformat();el(asset,'created',text=now);el(asset,'modified',text=now);el(asset,'unit',{'name':'meter','meter':'1'});el(asset,'up_axis',text='Z_UP')
    effects=el(root,'library_effects');materials=el(root,'library_materials');geometries=el(root,'library_geometries');vs=el(root,'library_visual_scenes');scene=el(vs,'visual_scene',{'id':'Scene','name':'Site'});collections={};mats={};face_count=0
    for i,obj in enumerate(data['objects']):
        material_key=(obj['material'],tuple(obj['color']))
        if material_key not in mats:
            mid='mat'+str(len(mats));mats[material_key]=mid;effect=el(effects,'effect',{'id':mid+'-effect'});profile=el(effect,'profile_COMMON');tech=el(profile,'technique',{'sid':'common'});lambert=el(tech,'lambert');diffuse=el(lambert,'diffuse');el(diffuse,'color',text=' '.join(map(str,[*obj['color'],1])));mat=el(materials,'material',{'id':mid,'name':obj['material']});el(mat,'instance_effect',{'url':'#'+mid+'-effect'})
        mid=mats[material_key];gid='geometry'+str(i);geom=el(geometries,'geometry',{'id':gid,'name':obj['name']});mesh=el(geom,'mesh');source=el(mesh,'source',{'id':gid+'-positions'});vals=[v for p in obj['vertices'] for v in p];el(source,'float_array',{'id':gid+'-array','count':str(len(vals))},' '.join(format(v,'.12g') for v in vals));tc=el(source,'technique_common');ac=el(tc,'accessor',{'source':'#'+gid+'-array','count':str(len(obj['vertices'])),'stride':'3'})
        for axis in 'XYZ':el(ac,'param',{'name':axis,'type':'float'})
        vert=el(mesh,'vertices',{'id':gid+'-vertices'});el(vert,'input',{'semantic':'POSITION','source':'#'+gid+'-positions'})
        faces=[f for f in obj['faces'] if len(f)>=3 and len(set(f))==len(f)];poly=el(mesh,'polylist',{'count':str(len(faces)),'material':'surface'});el(poly,'input',{'semantic':'VERTEX','source':'#'+gid+'-vertices','offset':'0'});el(poly,'vcount',text=' '.join(str(len(f)) for f in faces));el(poly,'p',text=' '.join(str(v) for f in faces for v in f));face_count+=len(faces)
        cn=obj.get('collection','Geometry')
        if cn not in collections:collections[cn]=el(scene,'node',{'id':'collection'+str(len(collections)),'name':cn,'type':'NODE'})
        node=el(collections[cn],'node',{'id':'object'+str(i),'name':obj['name'],'type':'NODE'});inst=el(node,'instance_geometry',{'url':'#'+gid});bm=el(inst,'bind_material');tech=el(bm,'technique_common');el(tech,'instance_material',{'symbol':'surface','target':'#'+mid})
    sc=el(root,'scene');el(sc,'instance_visual_scene',{'url':'#Scene'});output_path.parent.mkdir(parents=True,exist_ok=True);ET.ElementTree(root).write(output_path,encoding='utf-8',xml_declaration=True)
    # Structural validation only, not a claim of opening in SketchUp.
    parsed=ET.parse(output_path);actual=len(parsed.findall('.//{'+ns+'}geometry'));assert actual==len(data['objects'])
    report={'format':'COLLADA 1.4.1','units':'metres','up_axis':'Z_UP','geometry_objects':actual,'faces':face_count,'validation':'XML structure and object count; target-application import not tested'};output_path.with_suffix('.conversion.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps(report));return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',required=True);p.add_argument('--output',required=True);p.add_argument('--overwrite',action='store_true');a=p.parse_args();convert(a.input,a.output,a.overwrite)
