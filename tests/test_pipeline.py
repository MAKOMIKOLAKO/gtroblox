import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import pytest
from shapely.geometry import Polygon, Point, LineString, box
from campus.cache import HttpCache, AcquisitionError
from campus.coordinates import LocalFrame
from campus.ingest import Feature, relation_geometry, parse_elements, read_geojson
from campus.schema import Architecture, Facade, Observation
from campus.architecture import fallback, number
from campus.geometry import Generator, Scene, triangles, dot, cross
from campus.terrain import Elevation
from campus.export import export
from campus.imagery import allowed_license
from campus.evaluation import feedback_loop, compare_masks


def flat_terrain(tmp_path,radius=100):
    t=Elevation(LocalFrame(48,8),HttpCache(tmp_path/"cache",offline=True),"none")
    t.prepare(radius,8)
    return t


def campus_fixture():
    # Concave, courtyard and rotated buildings, an outdoor path, and a green.
    return [
        Feature("way/1",{"building":"university","name":"Engineering Hall","building:levels":"4","roof:shape":"gabled"},
                Polygon([(-40,-25),(-10,-25),(-10,-15),(-25,-15),(-25,5),(-40,5)])),
        Feature("relation/2",{"building":"university","name":"Court Hall","height":"14"},
                Polygon([(20,10),(60,10),(60,50),(20,50)],holes=[[(30,20),(50,20),(50,40),(30,40)]])),
        Feature("way/3",{"highway":"footway"},LineString([(-70,0),(0,0),(60,-30)])),
        Feature("way/4",{"landuse":"grass","name":"Main Green"},box(-10,10,10,60)),
    ]


def test_projection_metric_orientation_and_roundtrip():
    frame=LocalFrame(33.77,-84.39)
    x,z=frame.project(-84.389,33.771)
    assert x>0 and z<0
    lon,lat=frame.unproject(x,z)
    assert lon==pytest.approx(-84.389,abs=1e-9)
    assert lat==pytest.approx(33.771,abs=1e-9)
    assert 90<x<95 and -113<z<-109
    assert frame.project(frame.lon,frame.lat)==pytest.approx((0,0),abs=1e-7)


@pytest.mark.parametrize("poly",[
    Polygon([(0,0),(10,0),(10,2),(3,2),(3,10),(0,10)]),
    Polygon([(0,0),(20,0),(20,20),(0,20)],holes=[[(5,5),(15,5),(15,15),(5,15)]])])
def test_constrained_triangulation_preserves_concavities_and_holes(poly):
    ts=[Polygon(t) for t in triangles(poly)]
    assert sum(t.area for t in ts)==pytest.approx(poly.area,abs=1e-7)
    assert all(poly.covers(t) for t in ts)


def test_wedge_frames_are_orthonormal_and_cover_triangle():
    sc=Scene()
    sc.triangle("A","Triangle",[(0,5,0),(9,5,0),(3,5,7)],2,"#abcdef")
    assert len(sc.parts)==2
    assert sum(p.size[1]*p.size[2]/2 for p in sc.parts)==pytest.approx(31.5)
    for p in sc.parts:
        columns=[p.rotation[i::3] for i in range(3)]
        assert all(dot(c,c)==pytest.approx(1) for c in columns)
        assert dot(columns[0],columns[1])==pytest.approx(0)
        assert dot(cross(columns[0],columns[1]),columns[2])==pytest.approx(1)
        assert p.size[0]==2


def test_fragmented_relation_with_courtyard():
    def way(points,role):return {"type":"way","role":role,"geometry":[{"lon":x,"lat":y} for x,y in points]}
    raw={"members":[way([(0,0),(10,0),(10,10)],"outer"),way([(10,10),(0,10),(0,0)],"outer"),
                    way([(3,3),(7,3),(7,7),(3,7),(3,3)],"inner")]}
    poly=relation_geometry(raw)
    assert poly.area==84
    assert not poly.contains(Point(5,5))


def test_no_duplicate_relation_members():
    coords=[{"lon":x,"lat":y} for x,y in [(8,48),(8.001,48),(8.001,48.001),(8,48)]]
    raw={"elements":[{"type":"relation","id":2,"tags":{"type":"multipolygon","building":"yes"},
        "members":[{"type":"way","ref":1,"role":"outer","geometry":coords}]},
        {"type":"way","id":1,"tags":{"building":"yes"},"geometry":coords}]}
    result=parse_elements(raw,LocalFrame(48,8))
    assert len(result)==1 and result[0].id=="relation/2"


def test_cache_offline_content_addressing(tmp_path):
    cache=HttpCache(tmp_path,offline=True)
    assert cache.key("x",b"a")!=cache.key("x",b"b")
    with pytest.raises(AcquisitionError,match="Offline cache miss"):cache.get("https://example.invalid")
    (tmp_path/(cache.key("https://example.invalid")+".bin")).write_bytes(b"cached")
    assert cache.get("https://example.invalid")==b"cached"


def test_schema_rejects_impossible_or_unverified_acceptance():
    with pytest.raises(ValueError):Architecture(building_id="1",name="Hall",height=3,floors=10)
    with pytest.raises(ValueError):Facade(window_spacing=-2)
    with pytest.raises(ValueError):Observation(building_id="1",iteration=0,status="accepted")
    with pytest.raises(ValueError):Architecture(building_id="1",name="Hall",height=float("nan"),floors=1)


def test_license_gate():
    assert allowed_license("CC BY-SA 4.0")
    assert allowed_license("Public domain")
    assert allowed_license("CC0")
    assert not allowed_license("CC BY-NC-SA 4.0")
    assert not allowed_license("All rights reserved")
    assert not allowed_license("GFDL")


def test_height_units_and_fallback():
    assert number("50 ft")==pytest.approx(15.24)
    spec=fallback(campus_fixture()[0])
    assert spec.height==15.2 and spec.floors==4 and spec.roof=="gabled"


def test_explicit_osm_height_includes_pitched_roof():
    feature=Feature('way/roof',{'building':'yes','height':'18','roof:shape':'gabled','roof:height':'3'},box(0,0,10,20))
    spec=fallback(feature)
    assert spec.height==15 and spec.roof_height==3
    assert spec.height+spec.roof_height==18


def test_terrain_interpolation_matches_triangles(tmp_path):
    t=flat_terrain(tmp_path)
    t.grid=[[0,2],[4,12]]
    assert t.height(-50,-50)==pytest.approx(1.5)
    assert t.height(50,50)==pytest.approx(7.5)
    assert t.height(0,0)==pytest.approx(3)


@pytest.mark.parametrize("roof",["flat","gabled","hipped","pyramidal","skillion"])
def test_roofs_build_on_arbitrary_footprint(tmp_path,roof):
    f=campus_fixture()[0];spec=fallback(f);spec.roof=roof
    generator=Generator(flat_terrain(tmp_path))
    generator.building(f,spec)
    roofs=[p for p in generator.scene.parts if p.name=="Roof"]
    assert roofs and all(all(math.isfinite(v) for v in p.pos) for p in roofs)
    if roof!="flat":assert max(p.pos[1] for p in roofs)>spec.height+.2


def test_end_to_end_determinism_spawn_and_export(tmp_path):
    features=campus_fixture();specs={f.id:fallback(f) for f in features if "building" in f.tags}
    t=flat_terrain(tmp_path)
    a=Generator(t,seed=21).generate(features,specs)
    b=Generator(t,seed=21).generate(features,specs)
    assert a.dump()==b.dump()
    assert len(a.buildings)==2 and len(a.parts)>200
    assert not any(f.geometry.buffer(2).contains(Point(a.spawn[0],a.spawn[2])) for f in features if "building" in f.tags)
    export(a,tmp_path,"Fixture University",3.5714285714)
    place=ET.parse(tmp_path/"campus.rbxlx").getroot()
    assert len(place.findall('.//Item[@class="SpawnLocation"]'))==1
    assert len(place.findall('.//Item[@class="WedgePart"]'))>100
    parts=[i for i in place.iter("Item") if i.get("class") in ("Part","WedgePart","SpawnLocation")]
    assert len(parts)==len(a.parts)
    assert all(p.find('./Properties/bool[@name="Anchored"]').text=="true" for p in parts)
    assert place.find('.//bool[@name="StreamingEnabled"]').text=="true"
    assert (tmp_path/"default.project.json").is_file()


def test_instance_budget_fails_explicitly():
    sc=Scene(max_parts=1)
    sc.part("x","one",(0,0,0),(1,1,1),"#ffffff")
    with pytest.raises(ValueError,match="budget"):sc.part("x","two",(0,0,0),(1,1,1),"#ffffff")


def test_binary_mask_measurements(tmp_path):
    from PIL import Image
    a=Image.new("L",(4,4),0);b=Image.new("L",(4,4),0)
    for x in range(2):
        for y in range(2):a.putpixel((x,y),255);b.putpixel((x+1,y),255)
    a.save(tmp_path/"a.png");b.save(tmp_path/"b.png")
    assert compare_masks(tmp_path/"a.png",tmp_path/"b.png")==pytest.approx(1/3)


def test_vision_malformed_response_falls_back_without_leaking_key(tmp_path,monkeypatch,caplog):
    from campus.architecture import VisionAnalyzer
    from campus.schema import Reference
    monkeypatch.setenv("OPENAI_API_KEY","test-secret-never-log")
    def fail(*args,**kwargs):raise OSError("unavailable")
    monkeypatch.setattr("urllib.request.urlopen",fail)
    f=campus_fixture()[0];baseline=fallback(f)
    image=tmp_path/"image.jpg";image.write_bytes(b"fixture")
    ref=Reference(title="Hall",page_url="https://example.org",image_url="https://example.org/image",license="CC0",license_url="",author="",local_path=str(image))
    assert VisionAnalyzer("configured-model",tmp_path/"vision").analyze(f,baseline,[ref])==baseline
    assert "test-secret" not in caplog.text


def test_terrain_top_matches_dem_and_paths_clear_it(tmp_path):
    t=flat_terrain(tmp_path);g=Generator(t);g.terrain_geometry()
    for part in g.scene.parts:
        if part.name!='Ground':continue
        # Thickness is local X, whose global Y component is +/-1 on flat DEM.
        y_top=part.pos[1]+abs(part.rotation[3])*part.size[0]/2
        assert y_top==pytest.approx(0,abs=1e-6)
    g.features(campus_fixture(),box(-40,-25,-10,5))
    paths=[p for p in g.scene.parts if p.name=='Path']
    assert paths and all(p.pos[1]-p.size[1]/2>0 for p in paths)


def test_overture_geojson_fields_are_normalized(tmp_path):
    p=tmp_path/'extra.geojson'
    p.write_text(json.dumps({'type':'FeatureCollection','features':[{'type':'Feature','id':'gers-example',
        'geometry':{'type':'Polygon','coordinates':[[[8,48],[8.001,48],[8.001,48.001],[8,48]]]},
        'properties':{'type':'building','names':{'primary':'New Hall'},'height':18,'num_floors':5,'roof_shape':'gabled'}}]}))
    f=read_geojson(p,LocalFrame(48,8))[0]
    assert f.tags['building']=='yes' and f.tags['name']=='New Hall'
    spec=fallback(f);assert spec.floors==5 and spec.height+spec.roof_height==18 and spec.roof=='gabled'
    assert spec.source=='external-gis' and not any('openstreetmap.org/external' in url for url in spec.evidence)


def test_sloping_terrain_uses_upper_surface_not_midplane(tmp_path):
    t=flat_terrain(tmp_path)
    t.grid=[[20+.1*(-100+ix*25)+.2*(-100+iz*25) for ix in range(9)] for iz in range(9)]
    g=Generator(t);g.terrain_geometry()
    normal=(-.1,1,-.2);length=math.sqrt(dot(normal,normal));normal=tuple(v/length for v in normal)
    for part in g.scene.parts:
        if part.name!='Ground':continue
        signed=dot(part.pos,normal)-20/length
        assert signed+part.size[0]/2==pytest.approx(0,abs=1e-6)


def test_packed_transport_preserves_geometry(tmp_path):
    from campus.packing import batches
    from dataclasses import asdict
    scene=Scene();scene.part('Buildings/Hall','Window',(1.234567,2,3),(1,2,.2),'#abcdef','Glass',collide=False,text='Hall')
    packed=list(batches({'studs_per_m':3.57,'parts':[asdict(p) for p in scene.parts]}))[0]
    row=packed['p'][0]
    assert packed['models'][row[0]-1]=='Buildings/Hall'
    assert row[2:5]==pytest.approx([1.2346,2,3])
    assert packed['rotations'][row[10]-1]==tuple(scene.parts[0].rotation)
    assert row[12]==0 and packed['texts'][row[13]-1]=='Hall'


def test_bounded_feedback_loop_actually_regenerates_and_rejects_missing_evidence(tmp_path):
    import sys
    from PIL import Image
    for name in ('view0','view1','reference'):Image.new('RGB',(2,2),'white').save(tmp_path/(name+'.png'))
    renderer=tmp_path/'renderer.py'
    renderer.write_text("import json,sys,pathlib\nr=json.load(open(sys.argv[1]));p=pathlib.Path(sys.argv[1]).parent\njson.dump({'images':[str(p/'view0.png'),str(p/'view1.png')]},open(r['response_path'],'w'))\n")
    evaluator=tmp_path/'evaluator.py'
    evaluator.write_text("import json,sys,pathlib\nr=json.load(open(sys.argv[1]));p=pathlib.Path(sys.argv[1]).parent\ns=r['spec'];s['height']+=1\no={'building_id':s['building_id'],'iteration':r['iteration'],'rendered_images':r['rendered_images'],'reference_images':[str(p/'reference.png')],'silhouette_iou':.5,'facade_color_error':.3,'status':'inspected'}\njson.dump({'observation':o,'proposed_spec':s},open(r['response_path'],'w'))\n")
    initial=fallback(campus_fixture()[0]);regenerated=[]
    result,history=feedback_loop(initial,tmp_path,[sys.executable,str(renderer)],[sys.executable,str(evaluator)],
                                regenerate=lambda s:regenerated.append(s.height),max_iterations=2)
    assert len(history)==2 and all(h['status']=='rejected' for h in history)
    assert regenerated==[initial.height,initial.height+1]
    assert result.height==initial.height+1
    with pytest.raises(ValueError):feedback_loop(initial,tmp_path,[],[],regenerate=lambda _:None,max_iterations=6)
