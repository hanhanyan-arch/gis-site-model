"""Prepared GIS polygons -> native 3DM without Blender or a running Rhino.
Buildings become capped Rhino Extrusions with inner profiles, not mesh facsimiles.
Flat land/water features become triangulated meshes preserving island holes.
Dependencies: shapely >=2.1, rhino3dm. Source heights must be normalized first.
"""
import argparse,json,math
from pathlib import Path
import rhino3dm as r3
from direct_geometry import args,prepare,mesh

def main():
    p=argparse.ArgumentParser(description=__doc__);args(p);p.add_argument('--version',type=int,choices=[6,7,8],default=7,help='Requested 3DM archive major version; verified after writing');a=p.parse_args();out=Path(a.output)
    if out.suffix.lower()!='.3dm':raise ValueError('Output must have .3dm extension')
    if out.exists() and not a.overwrite:raise FileExistsError(out)
    records,reference=prepare(a.input,a.coordinates,a.origin,a.default_building_height);doc=r3.File3dm();doc.Settings.ModelUnitSystem=r3.UnitSystem.Meters;doc.Settings.ModelAbsoluteTolerance=.001;doc.ApplicationName='gis-site-model';doc.StartSectionComments='GIS context model; heights and source accuracy are documented per object, not surveyed by this exporter.'
    layers={};materials={};expected=[]
    def color(c):return tuple(round(255*(12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055)) for v in c)+(255,)
    def curve(ring):return r3.PolylineCurve([r3.Point3d(x,y,0) for x,y in ring.coords])
    for r in records:
        cat=r['category'];rgba=color(r['color']);material_key=(cat,rgba)
        if cat not in layers:
            layer=r3.Layer();layer.Name=cat;layer.Color=rgba;layers[cat]=doc.Layers.Add(layer)
        if material_key not in materials:
            material=r3.Material();material.Name=cat;material.DiffuseColor=rgba;materials[material_key]=doc.Materials.Add(material)
        attr=r3.ObjectAttributes();attr.Name=r['name'];attr.LayerIndex=layers[cat];attr.MaterialIndex=materials[material_key];attr.MaterialSource=r3.ObjectMaterialSource.MaterialFromObject;attr.ObjectColor=rgba;attr.ColorSource=r3.ObjectColorSource.ColorFromObject
        for k,v in r['metadata'].items():attr.SetUserString(str(k),json.dumps(v,ensure_ascii=False) if not isinstance(v,str) else v)
        attr.SetUserString('generator','standalone GIS -> 3DM');poly=r['polygon']
        if r['building']:
            e=r3.Extrusion()
            if not e.SetPathAndUp(r3.Point3d(0,0,r['z']),r3.Point3d(0,0,r['top']),r3.Vector3d(0,1,0)):raise ValueError('Invalid extrusion path '+r['name'])
            if not e.SetOuterProfile(curve(poly.exterior),True):raise ValueError('Invalid outer profile '+r['name'])
            for hole in poly.interiors:
                if not e.AddInnerProfile(curve(hole)):raise ValueError('Inner profile rejected '+r['name'])
            if not e.IsValid or not e.IsSolid or e.ProfileCount!=1+len(poly.interiors):raise ValueError('Extrusion validation failed '+r['name'])
            doc.Objects.AddExtrusion(e,attr);expected.append(('Extrusion',1+len(poly.interiors),[poly.bounds[0],poly.bounds[1],r['z'],poly.bounds[2],poly.bounds[3],r['top']]))
        else:
            verts,faces,_=mesh(poly,r['z'],r['top']);m=r3.Mesh()
            for v in verts:m.Vertices.Add(*v)
            for f in faces:m.Faces.AddFace(*f)
            m.Normals.ComputeNormals();m.Compact()
            if not m.IsValid:raise ValueError('Invalid surface mesh '+r['name'])
            doc.Objects.AddMesh(m,attr);expected.append(('Mesh',0,[poly.bounds[0],poly.bounds[1],r['z'],poly.bounds[2],poly.bounds[3],r['top']]))
    out.parent.mkdir(parents=True,exist_ok=True)
    if not doc.Write(str(out),a.version):raise RuntimeError('3DM serialization failed')
    loaded=r3.File3dm.Read(str(out))
    if loaded is None or len(loaded.Objects)!=len(expected):raise RuntimeError('3DM object count read-back failed')
    problems=[];max_error=0
    for i,(obj,check) in enumerate(zip(loaded.Objects,expected)):
        typ,profiles,bb=check;g=obj.Geometry
        if not g.IsValid:problems.append('invalid geometry '+str(i))
        if typ=='Extrusion' and (not isinstance(g,r3.Extrusion) or not g.IsSolid or g.ProfileCount!=profiles):problems.append('solid/hole mismatch '+str(i))
        bounds=g.GetBoundingBox();actual=[bounds.Min.X,bounds.Min.Y,bounds.Min.Z,bounds.Max.X,bounds.Max.Y,bounds.Max.Z];max_error=max(max_error,max(abs(x-y) for x,y in zip(actual,bb)))
        if obj.Attributes.GetUserString('source_id')!=records[i]['metadata']['source_id']:problems.append('metadata mismatch '+str(i))
    report={'format':'3DM','requested_major_version':a.version,'archive_version':r3.File3dm.ReadArchiveVersion(str(out)),'objects':len(expected),'capped_extrusions':sum(t[0]=='Extrusion' for t in expected),'surface_meshes':sum(t[0]=='Mesh' for t in expected),'unit_metres':loaded.Settings.ModelUnitSystem==r3.UnitSystem.Meters,'maximum_bbox_error_m':max_error,'problems':problems,'georeference':reference,'validation':'rhino3dm file read-back, units, solids, inner profiles, bounds and source IDs; not a GUI/render check'}
    report['passed']=not problems and max_error<.001 and report['unit_metres'] and report['archive_version']==a.version*10;out.with_suffix('.conversion.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=True));assert report['passed']

if __name__=='__main__':main()
