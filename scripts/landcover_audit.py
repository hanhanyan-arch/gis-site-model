"""Audit local EPSG:3857 polygon land cover, retaining unclassified land.
Categories: water, building, building_part, paths, paving, green_reference,
green, green_measured, canopy_measured, bridge. Measured classes require
properties.measurement_basis. Canopy and bridges are overlays, not land sums.
Dependency: shapely. --output is a directory. Local approximation only.
"""
import argparse,json,math,csv
from pathlib import Path
from shapely.geometry import shape,mapping
from shapely.ops import unary_union

def read_fc(path):
    data=json.loads(Path(path).read_text(encoding='utf8'))
    crs=data.get('crs',{}).get('properties',{}).get('name','').upper()
    if crs not in ['EPSG:3857','URN:OGC:DEF:CRS:EPSG::3857']:
        raise ValueError(str(path)+': explicit EPSG:3857 CRS required; reproject first')
    return data

def audit(boundary_file,features_file,latitude,output,boundary_id=None):
    if abs(latitude)>80:raise ValueError('Use an appropriate local/equal-area CRS at this latitude')
    boundary_data=read_fc(boundary_file);data=read_fc(features_file)
    boundary_features=boundary_data['features']
    if boundary_id:
        boundary_features=[f for f in boundary_features if f.get('properties',{}).get('source_id')==boundary_id]
        if not boundary_features:raise ValueError('Boundary source_id not found: '+boundary_id)
    boundary=unary_union([shape(f['geometry']) for f in boundary_features])
    if not boundary.is_valid or boundary.is_empty or boundary.geom_type not in ['Polygon','MultiPolygon']:raise ValueError('Invalid polygon boundary')
    scale=math.cos(math.radians(latitude));factor=scale*scale
    xmin,ymin,xmax,ymax=boundary.bounds
    if max(xmax-xmin,ymax-ymin)*scale>20000:raise ValueError('Extent exceeds 20 km; use an appropriate projected/geodesic area workflow')
    groups={};ignored=[]
    aliases={'building_part':'building','paving':'paths','green':'green_reference'}
    supported={'water','building','paths','green_measured','green_reference','canopy_measured','bridge'}
    for i,f in enumerate(data['features']):
        props=f.get('properties',{});cat=aliases.get(props.get('category'),props.get('category'))
        if cat not in supported:continue
        if cat in ['green_measured','canopy_measured'] and not props.get('measurement_basis'):raise ValueError('Measured class without measurement_basis at feature '+str(i))
        g=shape(f['geometry'])
        if g.geom_type not in ['Polygon','MultiPolygon']:ignored.append({'feature':i,'category':cat,'reason':'non-area geometry; buffer with documented width first'});continue
        if not g.is_valid:raise ValueError('Invalid polygon at feature '+str(i)+'; repair with traceable changes first')
        groups.setdefault(cat,[]).append(g.intersection(boundary))
    empty=boundary.difference(boundary);raw={k:unary_union(v) for k,v in groups.items()}
    order=['water','building','paths','green_measured','green_reference'];occupied=empty;parts={}
    for cat in order:
        g=raw.get(cat,empty).difference(occupied);parts[cat]=g;occupied=occupied.union(g)
    parts['other']=boundary.difference(occupied)
    overlaps={}
    for i,c1 in enumerate(order):
        for c2 in order[i+1:]:
            area=raw.get(c1,empty).intersection(raw.get(c2,empty)).area*factor
            if area>.000001:overlaps[c1+' / '+c2]=area
    area=boundary.area*factor;areas={k:g.area*factor for k,g in parts.items()}
    result={'crs':'EPSG:3857','area_method':'local cos(latitude)^2 correction, small extent only','origin_latitude':latitude,'boundary_area_m2':area,'partition_areas_m2':areas,'raw_input_overlaps_m2':overlaps,'partition_closure_error_m2':abs(sum(areas.values())-area),'ignored_non_area_features':ignored,'reference_green_data_present':'green_reference' in raw,'reference_green_fill_fraction':areas['green_reference']/area if 'green_reference' in raw else None,'reference_green_status':'reference polygons supplied; completeness unverified' if 'green_reference' in raw else 'no reference green data supplied; zero partition area does NOT mean actual green area is zero','surveyed_green_space_ratio':'not established: requires verified full coverage and denominator','surveyed_green_cover_ratio':'not established: requires verified full canopy coverage and denominator','green_measured_union_m2':raw.get('green_measured',empty).area*factor if 'green_measured' in raw else None,'canopy_measured_union_m2':raw.get('canopy_measured',empty).area*factor if 'canopy_measured' in raw else None,'bridge_projection_m2_not_added_to_land_sum':raw.get('bridge',empty).area*factor}
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    (out/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    fc={'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:3857'}},'features':[{'type':'Feature','properties':{'category':k,'area_m2':areas[k]},'geometry':mapping(g)} for k,g in parts.items() if not g.is_empty]}
    (out/'partition.geojson').write_text(json.dumps(fc,ensure_ascii=False),encoding='utf8')
    with (out/'areas.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['category','area_m2_model','fraction_of_boundary_not_surveyed','data_status']);w.writerows((k,v,v/area,'unclassified remainder' if k=='other' else 'polygons supplied; completeness unverified' if k in raw else 'no polygons supplied; not an actual zero') for k,v in areas.items())
    print(json.dumps(result,ensure_ascii=True));return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--boundary',required=True);p.add_argument('--boundary-id',help='Select one source_id from a mixed boundary file, e.g. way/12345');p.add_argument('--features',required=True);p.add_argument('--origin-lat',required=True,type=float);p.add_argument('--output',required=True);a=p.parse_args();audit(a.boundary,a.features,a.origin_lat,a.output,a.boundary_id)
