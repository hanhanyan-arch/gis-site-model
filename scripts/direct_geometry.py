"""Shared local-metre polygon preparation for direct SKP/Rhino generation.
Dependencies: shapely >= 2.1. Input is prepared polygon GeoJSON, not raw OSM.
Buildings require height_m (roof above datum), optional min_height_m and
height_method. Missing heights fail unless an explicit placeholder is supplied.
"""
import json,math,argparse
from pathlib import Path
from shapely.geometry import shape,Polygon
from shapely.geometry.polygon import orient
from shapely.affinity import affine_transform
from shapely import constrained_delaunay_triangles

BUILDINGS={'building','building_part','buildings'}
SURFACES={'water','green_reference','green_measured','green','paths','paving','paths_and_paving','ground','other','other_land_unverified','bridge','sport'}
PALETTE={'water':(.15,.4,.52),'green_reference':(.23,.4,.28),'green_measured':(.23,.4,.28),'green':(.23,.4,.28),'paths':(.6,.56,.47),'paving':(.6,.56,.47),'paths_and_paving':(.6,.56,.47),'ground':(.65,.67,.62),'other':(.58,.56,.50),'other_land_unverified':(.58,.56,.50),'bridge':(.65,.62,.55),'sport':(.27,.43,.35),'building':(.85,.85,.81),'placeholder':(.72,.65,.51)}
def args(parser):
    parser.add_argument('--input',required=True);parser.add_argument('--output',required=True);parser.add_argument('--coordinates',choices=['auto','mercator','metres'],default='auto',help='auto accepts declared EPSG:3857 or LOCAL_METRES; metres explicitly asserts metre-projected/local XY')
    parser.add_argument('--origin',nargs=2,type=float,metavar=('X','Y'));parser.add_argument('--default-building-height',type=float,help='Explicit placeholder height above datum; never treated as measured');parser.add_argument('--overwrite',action='store_true')
def polygons(g):
    if g.geom_type=='Polygon':yield g
    else:
        for q in getattr(g,'geoms',[]):yield from polygons(q)
def prepare(input_path,coordinates='auto',origin=None,default_height=None):
    data=json.loads(Path(input_path).read_text(encoding='utf8'));crs=data.get('crs',{}).get('properties',{}).get('name','').upper()
    if coordinates=='auto':
        if crs in ['EPSG:3857','URN:OGC:DEF:CRS:EPSG::3857']:coordinates='mercator'
        elif crs=='LOCAL_METRES':coordinates='metres'
        else:raise ValueError('Declare source CRS or explicitly choose --coordinates metres for known metre-projected/local coordinates')
    if crs in ['EPSG:4326','URN:OGC:DEF:CRS:OGC:1.3:CRS84']:raise ValueError('Longitude/latitude must be projected before modelling')
    raw=[];skipped=[]
    for i,f in enumerate(data.get('features',[])):
        p=dict(f.get('properties',{}));cat=p.get('category');g=shape(f['geometry'])
        if cat not in BUILDINGS|SURFACES or g.geom_type not in ['Polygon','MultiPolygon']:
            skipped.append({'feature':i,'category':cat,'geometry':g.geom_type});continue
        if not g.is_valid:raise ValueError('Invalid geometry at feature '+str(i)+'; repair and record the change first')
        if not g.is_empty:raw.append((i,p,g))
    if not raw:raise ValueError('No supported polygon geometry; inspect categories and prepare area features first')
    bounds=[min(g.bounds[0] for i,p,g in raw),min(g.bounds[1] for i,p,g in raw),max(g.bounds[2] for i,p,g in raw),max(g.bounds[3] for i,p,g in raw)]
    origin=list(origin) if origin is not None else [(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2]
    scale=1.;latitude=None
    if coordinates=='mercator':
        latitude=math.degrees(2*math.atan(math.exp(origin[1]/6378137))-math.pi/2)
        if abs(latitude)>80:raise ValueError('Use a suitable local projection at this latitude')
        scale=math.cos(math.radians(latitude))
        if max(bounds[2]-bounds[0],bounds[3]-bounds[1])*scale>20000:raise ValueError('Mercator local correction limited to 20 km; reproject to appropriate metres first')
    records=[]
    for i,p,g in raw:
        cat=p['category'];building=cat in BUILDINGS;p.setdefault('source_id','feature/'+str(i));p.setdefault('source','unspecified input')
        z=float(p.get('surface_z_m',.05 if cat=='water' else .1 if cat in ['paths','paving','paths_and_paving','bridge'] else .02));top=z
        if building:
            z=float(p.get('min_height_m',0))
            if p.get('height_m') is None:
                if default_height is None:raise ValueError(p['source_id']+': height_m missing; normalize heights or pass explicit --default-building-height')
                p['height_m']=float(default_height);p['height_method']='explicit placeholder; not measured'
            top=float(p['height_m']);p.setdefault('height_method','supplied height_m; verification not stated')
            if not top>z:raise ValueError(p['source_id']+': roof height must exceed min_height_m')
        if not all(math.isfinite(v) for v in [z,top]):raise ValueError('Non-finite height')
        local=affine_transform(g,[scale,0,0,scale,-origin[0]*scale,-origin[1]*scale])
        for part,poly in enumerate(polygons(local)):
            if poly.area<=1e-9:continue
            poly=orient(poly,sign=1.0)
            records.append({'name':str(p.get('name',p['source_id']))+'_'+str(part),'category':cat,'polygon':poly,'z':z,'top':top,'building':building,'metadata':p,'color':PALETTE['placeholder'] if building and 'placeholder' in p['height_method'].lower() else PALETTE['building'] if building else PALETTE[cat]})
    if not records:raise ValueError('All polygons empty/degenerate')
    return records,{'source_crs':crs,'coordinate_mode':coordinates,'source_origin':origin,'xy_scale_to_ground_metres':scale,'origin_latitude':latitude,'local_axes':'X east/source-X, Y north/source-Y, Z up','skipped_features':skipped}
def mesh(poly,z,top):
    verts=[];faces=[];lookup={}
    def v(x,y,h):
        key=(round(x,9),round(y,9),round(h,9))
        if key not in lookup:lookup[key]=len(verts);verts.append(list(key))
        return lookup[key]
    def face(indices):
        if len(set(indices))==len(indices):faces.append(indices)
    for tr in constrained_delaunay_triangles(poly).geoms:
        xy=list(tr.exterior.coords)[:3]
        if (xy[1][0]-xy[0][0])*(xy[2][1]-xy[0][1])-(xy[1][1]-xy[0][1])*(xy[2][0]-xy[0][0])<0:xy.reverse()
        face([v(x,y,top) for x,y in xy])
        if top>z:face([v(x,y,z) for x,y in reversed(xy)])
    if top>z:
        for ring in [poly.exterior,*poly.interiors]:
            pts=list(ring.coords)
            for a,b in zip(pts[:-1],pts[1:]):face([v(*a,z),v(*b,z),v(*b,top),v(*a,top)])
    adjacency={};normals=[]
    for i,f in enumerate(faces):
        a,b,c=[verts[k] for k in f[:3]];u=[b[k]-a[k] for k in range(3)];w=[c[k]-a[k] for k in range(3)];n=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]];length=math.sqrt(sum(v*v for v in n));normals.append([v/max(length,1e-30) for v in n])
        for a,b in zip(f,f[1:]+f[:1]):adjacency.setdefault(tuple(sorted((a,b))),[]).append(i)
    hidden={e for e,fs in adjacency.items() if len(fs)==2 and sum(a*b for a,b in zip(normals[fs[0]],normals[fs[1]]))>.99999}
    if top>z and any(len(fs)!=2 for fs in adjacency.values()):raise ValueError('Non-manifold extruded polygon; inspect near-duplicate boundary vertices')
    return verts,faces,[[tuple(sorted((f[i],f[(i+1)%len(f)]))) in hidden for i in range(len(f))] for f in faces]
