"""Normalize OSM ways and complete multipolygons to EPSG:3857 GeoJSON.
Dependency: shapely. No network or user application mutation.
"""
import argparse, json, math, xml.etree.ElementTree as ET
from pathlib import Path
from shapely.geometry import Polygon, LineString, mapping, box
from shapely.ops import unary_union, polygonize

def merc(lon, lat):
    if not -85.051129 <= lat <= 85.051129:
        raise ValueError('Outside supported Web Mercator latitude')
    return 6378137*math.radians(lon), 6378137*math.log(math.tan(math.pi/4+math.radians(lat)/2))

def category(t):
    if 'building:part' in t: return 'building_part'
    if 'building' in t: return 'building'
    if t.get('natural') == 'water' or t.get('waterway') == 'riverbank': return 'water'
    if t.get('leisure') == 'park': return 'park_boundary'
    if t.get('highway'): return 'paving' if t.get('area') == 'yes' or t.get('type') == 'multipolygon' else 'roads'
    if t.get('landuse') in ['grass', 'forest', 'meadow'] or t.get('natural') in ['wood','scrub'] or t.get('leisure') == 'garden': return 'green_reference'
    if t.get('leisure') in ['stadium','sports_centre','pitch','track']: return 'sport'
    return None

def extract(input_path, output_path, bbox=None):
    root=ET.parse(input_path).getroot()
    nodes={n.attrib['id']:merc(float(n.attrib['lon']),float(n.attrib['lat'])) for n in root.findall('node')}
    ways={w.attrib['id']:w for w in root.findall('way')}
    rels={r.attrib['id']:r for r in root.findall('relation')}
    tags=lambda e:{t.attrib['k']:t.attrib['v'] for t in e.findall('tag')}
    failures=[]; repairs=[]; cache={}
    def line(way_id):
        w=ways.get(way_id)
        if w is None: raise ValueError('missing way/'+way_id)
        refs=[n.attrib['ref'] for n in w.findall('nd')]
        missing=[v for v in refs if v not in nodes]
        if missing: raise ValueError('way/'+way_id+' missing nodes '+','.join(missing[:8]))
        if len(refs)<2: raise ValueError('way/'+way_id+' has fewer than 2 nodes')
        return LineString([nodes[r] for r in refs])
    def repaired(g, source_id):
        if not g.is_valid:
            g=g.buffer(0);repairs.append(source_id)
        if g.is_empty: raise ValueError('empty geometry '+source_id)
        return g
    def resolve(rid, stack=()):
        if rid in cache:return cache[rid]
        if rid in stack: raise ValueError('cyclic relation/'+rid)
        r=rels.get(rid)
        if r is None:raise ValueError('missing relation/'+rid)
        lines={'outer':[],'inner':[]}; surfaces={'outer':[],'inner':[]}
        for member in r.findall('member'):
            role=member.attrib.get('role') or 'outer'
            if role not in lines: continue
            typ=member.attrib['type'];ref=member.attrib['ref']
            if typ=='way':lines[role].append(line(ref))
            elif typ=='relation':surfaces[role].append(resolve(ref,(*stack,rid)))
        for role in lines:
            if lines[role]:
                merged=unary_union(lines[role]); rings=list(polygonize(merged))
                # Any unclosed member line is a real incompleteness, not a harmless hole.
                ring_edges=unary_union([p.boundary for p in rings])
                if not merged.difference(ring_edges).is_empty:
                    raise ValueError('unclosed '+role+' member ring in relation/'+rid)
                surfaces[role].extend(rings)
        if not surfaces['outer']:raise ValueError('no closed outer ring in relation/'+rid)
        g=repaired(unary_union(surfaces['outer']).difference(unary_union(surfaces['inner'])),'relation/'+rid)
        cache[rid]=g;return g
    clip=None
    if bbox:
        west,south,east,north=bbox
        if west>=east or south>=north:raise ValueError('bbox order must be west south east north; no dateline wrapping')
        clip=box(*merc(west,south),*merc(east,north))
    features=[]
    def add(g, t, source_id, relation=False):
        if clip is not None:g=g.intersection(clip)
        if g.is_empty:return
        features.append({'type':'Feature','geometry':mapping(g),'properties':{**t,'source':'OpenStreetMap contributors','source_id':source_id,'category':category(t),'relation_complete':True if relation else None}})
    for rid,r in rels.items():
        t=tags(r)
        if t.get('type')!='multipolygon' or category(t) is None:continue
        try:add(resolve(rid),t,'relation/'+rid,True)
        except ValueError as e:failures.append({'source_id':'relation/'+rid,'reason':str(e),'skipped':True})
    for wid,w in ways.items():
        t=tags(w);cat=category(t)
        if cat is None:continue
        try:
            g=line(wid);closed=g.is_closed
            if closed and cat!='roads':g=repaired(Polygon(g.coords),'way/'+wid)
            elif cat not in ['roads']:continue
            add(g,t,'way/'+wid)
        except ValueError as e:failures.append({'source_id':'way/'+wid,'reason':str(e),'skipped':True})
    output_path=Path(output_path);output_path.parent.mkdir(parents=True,exist_ok=True)
    fc={'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:3857'}},'features':features}
    output_path.write_text(json.dumps(fc,ensure_ascii=False),encoding='utf8')
    report={'features':len(features),'crs':'EPSG:3857','incomplete_or_invalid_features':failures,'geometry_repairs':repairs,'source_complete_for_emitted_relations':True,'scope_complete':not failures}
    output_path.with_suffix('.report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=True));return fc,report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',required=True);p.add_argument('--output',required=True);p.add_argument('--bbox',nargs=4,type=float,metavar=('WEST','SOUTH','EAST','NORTH'));a=p.parse_args();extract(a.input,a.output,a.bbox)
