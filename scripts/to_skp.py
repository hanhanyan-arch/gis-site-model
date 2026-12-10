"""Convert normalized metre mesh JSON (GIS or Blender) using the installed SketchUp C API."""
import ctypes as c,os,json,time,sys,argparse
from pathlib import Path
parser=argparse.ArgumentParser(description="Write/read native SKP using an installed Windows SketchUp C API")
parser.add_argument('--input',required=True)
parser.add_argument('--output',required=True)
parser.add_argument('--sdk-dir',required=True)
parser.add_argument('--overwrite',action='store_true')
args=parser.parse_args()
INPUT=Path(args.input).resolve();OUTPUT=Path(args.output).resolve();SDK=Path(args.sdk_dir).resolve()
if os.name!='nt':raise RuntimeError('Native converter requires Windows; use to_dae.py on other platforms')
if OUTPUT.suffix.lower()!='.skp':raise ValueError('Output must have .skp extension')
if OUTPUT.exists() and not args.overwrite:raise FileExistsError(OUTPUT)
OUTPUT.parent.mkdir(parents=True,exist_ok=True)
folder=os.add_dll_directory(str(SDK));sdk=c.CDLL(str(SDK/'SketchUpAPI.dll'))
class Ref(c.Structure):_fields_=[('ptr',c.c_void_p)]
class Point(c.Structure):_fields_=[('x',c.c_double),('y',c.c_double),('z',c.c_double)]
class Color(c.Structure):_fields_=[('red',c.c_uint8),('green',c.c_uint8),('blue',c.c_uint8),('alpha',c.c_uint8)]
class Bbox(c.Structure):_fields_=[('min_point',Point),('max_point',Point)]
R=Ref;PR=c.POINTER(R);S=c.c_size_t;PS=c.POINTER(S);B=c.c_bool;D=c.c_double;T=c.c_char_p
def bind(n,args,ret=c.c_int):f=getattr(sdk,n);f.argtypes=args;f.restype=ret;return f
signatures={
 'SUModelCreate':[PR],'SUModelRelease':[PR],'SUModelGetEntities':[R,PR],'SUModelSetName':[R,T],
 'SUModelSaveToFile':[R,T],'SUModelCreateFromFile':[PR,T],
 'SUGroupCreate':[PR],'SUGroupSetName':[R,T],'SUGroupGetEntities':[R,PR],'SUEntitiesAddGroup':[R,R],
 'SUGeometryInputCreate':[PR],'SUGeometryInputRelease':[PR],'SUGeometryInputSetVertices':[R,S,c.POINTER(Point)],
 'SULoopInputCreate':[PR],'SULoopInputRelease':[PR],'SULoopInputAddVertexIndex':[R,S],
 'SULoopInputEdgeSetHidden':[R,S,B],'SULoopInputEdgeSetSoft':[R,S,B],
 'SUGeometryInputAddFace':[R,PR,PS],'SUEntitiesFill':[R,R,B],
 'SUMaterialCreate':[PR],'SUMaterialSetName':[R,T],'SUMaterialSetColor':[R,c.POINTER(Color)],'SUModelAddMaterials':[R,S,PR],
 'SUDrawingElementSetMaterial':[R,R],'SUDrawingElementSetLayer':[R,R],
 'SULayerCreate':[PR],'SULayerSetName':[R,T],'SUModelAddLayers':[R,S,PR],
 'SUModelGetCamera':[R,PR],'SUCameraSetOrientation':[R,c.POINTER(Point),c.POINTER(Point),c.POINTER(Point)],'SUCameraSetOrthographicFrustumHeight':[R,D],'SUCameraSetAspectRatio':[R,D],
 'SUModelGetOptionsManager':[R,PR],'SUOptionsManagerGetOptionsProviderByName':[R,T,PR],
 'SUTypedValueCreate':[PR],'SUTypedValueSetInt32':[R,c.c_int32],'SUOptionsProviderSetValue':[R,T,R],'SUTypedValueRelease':[PR],
 'SUOptionsProviderGetValue':[R,T,PR],'SUTypedValueGetInt32':[R,c.POINTER(c.c_int32)],
 'SUEntitiesGetNumGroups':[R,PS],'SUEntitiesGetGroups':[R,S,PR,PS],'SUEntitiesGetNumFaces':[R,PS],
 'SUEntitiesGetBoundingBox':[R,c.POINTER(Bbox)]}
F={n:bind(n,a) for n,a in signatures.items()};F['SUGroupToDrawingElement']=bind('SUGroupToDrawingElement',[R],R)
initialize=bind('SUInitialize',[],None);terminate=bind('SUTerminate',[],None)
def check(n,*a):
 code=F[n](*a)
 if code!=0:raise RuntimeError(n+' failed: '+str(code))
def new(n):r=R();check(n,c.byref(r));return r
def get(n,r):out=R();check(n,r,c.byref(out));return out
def text(s):return s.encode('utf8')
def count(n,r):out=S();check(n,r,c.byref(out));return out.value
def group(parent,name):
 g=new('SUGroupCreate');check('SUGroupSetName',g,text(name));check('SUEntitiesAddGroup',parent,g);return g,get('SUGroupGetEntities',g)
def srgb(v):return round(255*(12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055))
initialize();model=R()
try:
 data=json.loads(INPUT.read_text(encoding='utf8'));assert data.get('units','metres')=='metres','Mesh cache must use metres';check('SUModelCreate',c.byref(model));root=get('SUModelGetEntities',model);check('SUModelSetName',model,text(OUTPUT.stem))
 materials={};layers={};containers={};face_counts=[];skipped_degenerate=[];start=time.time();IN=1/.0254
 for i,o in enumerate(data['objects']):
  if o['material'] not in materials:
   m=new('SUMaterialCreate');check('SUMaterialSetName',m,text(o['material']));color=Color(*(max(0,min(255,srgb(v))) for v in o['color']),255);check('SUMaterialSetColor',m,c.byref(color));check('SUModelAddMaterials',model,1,(R*1)(m));materials[o['material']]=m
  cn=o['collection']
  if cn not in containers:
   layer=new('SULayerCreate');check('SULayerSetName',layer,text(cn));check('SUModelAddLayers',model,1,(R*1)(layer));layers[cn]=layer
   cg,ce=group(root,cn);check('SUDrawingElementSetLayer',F['SUGroupToDrawingElement'](cg),layer);containers[cn]=ce
  g,entities=group(containers[cn],o['name']);check('SUDrawingElementSetMaterial',F['SUGroupToDrawingElement'](g),materials[o['material']])
  gi=new('SUGeometryInputCreate');vertices=(Point*len(o['vertices']))(*(Point(*(v*IN for v in p)) for p in o['vertices']));check('SUGeometryInputSetVertices',gi,len(vertices),vertices)
  for face,flags in zip(o['faces'],o['coplanar_edges']):
   if len(set(face))<3 or len(set(face))!=len(face):
    skipped_degenerate.append({'object':o['name'],'indices':face});continue
   loop=new('SULoopInputCreate')
   for index in face:check('SULoopInputAddVertexIndex',loop,index)
   for j,hidden in enumerate(flags):
    if hidden:check('SULoopInputEdgeSetHidden',loop,j,True);check('SULoopInputEdgeSetSoft',loop,j,True)
   check('SUGeometryInputAddFace',gi,c.byref(loop),None)
  check('SUEntitiesFill',entities,gi,True);check('SUGeometryInputRelease',c.byref(gi));fc=count('SUEntitiesGetNumFaces',entities);face_counts.append(fc)
  if not fc and o['faces']:raise RuntimeError('empty converted group: '+o['name'])
  if i%500==0:print('CONVERTED',i,'/',len(data['objects']),'elapsed',round(time.time()-start),flush=True)
 manager=get('SUModelGetOptionsManager',model);provider=R();check('SUOptionsManagerGetOptionsProviderByName',manager,b'UnitsOptions',c.byref(provider));tv=new('SUTypedValueCreate')
 for key,value in [(b'LengthUnit',4),(b'LengthFormat',0),(b'LengthPrecision',2)]:check('SUTypedValueSetInt32',tv,value);check('SUOptionsProviderSetValue',provider,key,tv)
 check('SUTypedValueRelease',c.byref(tv))
 cam=get('SUModelGetCamera',model);eye=Point(*(v*IN for v in data['camera']['eye']));target=Point(*(v*IN for v in data['camera'].get('target',[0,0,0])));up=Point(*data['camera']['up']);check('SUCameraSetOrientation',cam,c.byref(eye),c.byref(target),c.byref(up));check('SUCameraSetOrthographicFrustumHeight',cam,data['camera']['height']*IN);check('SUCameraSetAspectRatio',cam,data['camera']['aspect'])
 path=OUTPUT;check('SUModelSaveToFile',model,text(str(path)));check('SUModelRelease',c.byref(model));print('SAVED',path.name,path.stat().st_size,flush=True)
 # Round-trip using the installed SketchUp reader, preserving nested groups.
 check('SUModelCreateFromFile',c.byref(model),text(str(path)));root=get('SUModelGetEntities',model)
 def walk(entities):
  n=count('SUEntitiesGetNumGroups',entities);faces=count('SUEntitiesGetNumFaces',entities);groups=n
  if n:
   arr=(R*n)();retrieved=S();check('SUEntitiesGetGroups',entities,n,arr,c.byref(retrieved))
   for g in arr:
    ng,nf=walk(get('SUGroupGetEntities',g));groups+=ng;faces+=nf
  return groups,faces
 groups,faces=walk(root);box=Bbox();check('SUEntitiesGetBoundingBox',root,c.byref(box));bounds=[[getattr(pt,a)/IN for a in ['x','y','z']] for pt in [box.min_point,box.max_point]]
 expected_vertices=[p for o in data['objects'] for p in o['vertices']];expected=[[op(p[i] for p in expected_vertices) for i in range(3)] for op in [min,max]];max_bound_error=max(abs(bounds[i][j]-expected[i][j]) for i in [0,1] for j in range(3))
 manager=get('SUModelGetOptionsManager',model);provider=R();check('SUOptionsManagerGetOptionsProviderByName',manager,b'UnitsOptions',c.byref(provider));tv=new('SUTypedValueCreate');check('SUOptionsProviderGetValue',provider,b'LengthUnit',c.byref(tv));unit=c.c_int32();check('SUTypedValueGetInt32',tv,c.byref(unit));check('SUTypedValueRelease',c.byref(tv))
 report={'format':'Native SKP generated/read by installed SketchUp C API','source_mesh_objects':len(data['objects']),'source_buildings':len({o.get('source_object_name',o['name']) for o in data['objects'] if o.get('building')}),'source_faces':sum(len(o['faces']) for o in data['objects']),'removed_degenerate_faces':skipped_degenerate,'saved_faces':faces,'saved_nested_groups':groups,'collection_groups':len(containers),'materials':len(materials),'bounding_box_m':bounds,'maximum_extent_error_m':max_bound_error,'length_unit_meters':unit.value==4,'opened_with_installed_sdk':True,'sdk_directory':str(SDK),'file_size_bytes':path.stat().st_size}
 report['passed']=faces==sum(face_counts) and groups==len(data['objects'])+len(containers) and max_bound_error<.001 and unit.value==4
 OUTPUT.with_suffix('.conversion.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False,indent=2),flush=True);assert report['passed']
finally:
 if model.ptr:F['SUModelRelease'](c.byref(model))
 terminate()
