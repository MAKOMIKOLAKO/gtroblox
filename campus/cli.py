from __future__ import annotations
import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sys
import time
from shapely.geometry import Point
from .cache import HttpCache, AcquisitionError
from .ingest import acquire, save_features, read_geojson, polygons
from .architecture import fallback, VisionAnalyzer
from .imagery import ImageRetriever
from .schema import Architecture
from .terrain import Elevation
from .geometry import Generator
from .export import export
from .preview import map_svg


class JsonLog(logging.Formatter):
    def format(self,record):
        return json.dumps({"time":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"level":record.levelname,
                           "event":record.getMessage(),**{k:getattr(record,k) for k in ("source","building_id","detail","bytes") if hasattr(record,k)}})


def parser():
    p=argparse.ArgumentParser(description="Resolve a university and export a playable, geographically grounded Roblox campus")
    p.add_argument("--campus",required=True)
    p.add_argument("--focus",help="Optional named lawn/building; otherwise choose a central named green")
    p.add_argument("--radius",type=float,default=600,help="Half-width in metres (default 600)")
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--output",type=Path)
    p.add_argument("--cache",type=Path,default=Path("cache/http"))
    p.add_argument("--offline",action="store_true")
    p.add_argument("--snapshot",type=Path,help="Previously exported source.json for a fully repeatable geographic run")
    p.add_argument("--elevation-snapshot",type=Path)
    p.add_argument("--elevation",choices=["terrarium","usgs","none"],default="terrarium")
    p.add_argument("--terrain-cells",type=int,default=32)
    p.add_argument("--detail",choices=["low","medium"],default="medium")
    p.add_argument("--max-parts",type=int,default=80000)
    p.add_argument("--studs-per-meter",type=float,default=3.5714285714)
    p.add_argument("--imagery-limit",type=int,default=10,help="Maximum named buildings to research (0 disables)")
    p.add_argument("--priority",action="append",default=[],help="Prioritize references for matching building aliases; repeatable")
    p.add_argument("--vision-model",default=os.getenv("CAMPUS_VISION_MODEL"),help="Explicit opt-in model for paid image analysis, requires OPENAI_API_KEY")
    p.add_argument("--spec-dir",type=Path,help="Load previously validated architecture JSON files, keyed by OSM id")
    p.add_argument("--extra-geojson",type=Path)
    p.add_argument("--extra-attribution",help="Required license and source for external WGS84 GeoJSON")
    return p


def run(args):
    if not 100<=args.radius<=2500:raise ValueError("radius must be 100..2500 metres")
    if not 8<=args.terrain_cells<=128:raise ValueError("terrain-cells must be 8..128")
    if not .5<=args.studs_per_meter<=5:raise ValueError("studs-per-meter must be .5..5")
    if not 0<=args.imagery_limit<=100:raise ValueError("imagery-limit must be 0..100")
    if args.vision_model and not os.getenv("OPENAI_API_KEY"):raise ValueError("--vision-model requires OPENAI_API_KEY")
    if args.offline and args.vision_model:raise ValueError("Offline mode cannot call a vision API; supply --spec-dir instead")
    if args.extra_geojson and not args.extra_attribution:raise ValueError("--extra-geojson requires --extra-attribution")
    out=args.output or Path("output")/re.sub(r"[^a-z0-9]+","-",args.campus.lower()).strip("-")
    out.mkdir(parents=True,exist_ok=True)
    handler=logging.StreamHandler(sys.stderr);handler.setFormatter(JsonLog())
    logfile=logging.FileHandler(out/"generation.log",encoding="utf-8");logfile.setFormatter(JsonLog())
    logging.basicConfig(level=logging.INFO,handlers=[handler,logfile],force=True)
    log=logging.getLogger(__name__)
    started=time.monotonic()
    cache=HttpCache(args.cache,args.offline)
    source,frame,features=acquire(cache,args.campus,args.radius,args.focus,args.snapshot)
    frame.studs_per_m=args.studs_per_meter
    if args.extra_geojson:
        from shapely.geometry import box
        clip=box(-args.radius,-args.radius,args.radius,args.radius)
        extra=[f for f in read_geojson(args.extra_geojson,frame) if f.geometry.intersects(clip)]
        # Explicit external buildings take precedence over substantially overlapping OSM
        # outlines; retain OSM semantic tags where the external dataset is less detailed.
        for new in extra:
            if "building" not in new.tags:continue
            matches=[old for old in features if "building" in old.tags and old.geometry.intersects(new.geometry) and
                     old.geometry.intersection(new.geometry).area/max(old.geometry.union(new.geometry).area,.01)>.6]
            if matches:
                new.tags={**max(matches,key=lambda f:f.geometry.area).tags,**new.tags}
                removed={f.id for f in matches};features=[f for f in features if f.id not in removed]
        features.extend(extra)
    (out/"source.json").write_text(json.dumps(source,ensure_ascii=False),encoding="utf-8")
    save_features(features,out/"features.geojson")
    terrain=Elevation(frame,cache,args.elevation)
    elevation_snapshot=json.loads(args.elevation_snapshot.read_text(encoding="utf-8")) if args.elevation_snapshot else None
    log.info("terrain_acquisition")
    terrain.prepare(args.radius,args.terrain_cells,elevation_snapshot)
    (out/"elevation.json").write_text(json.dumps(terrain.dump()),encoding="utf-8")
    buildings=[f for f in features if (f.tags.get("building") not in (None,"no") or f.tags.get("building:part") not in (None,"no")) and polygons(f.geometry)]
    if not buildings:raise AcquisitionError("No building polygons found in the selected campus area")
    log.info("features_acquired",extra={"detail":f"{len(features)} geographic features; {len(buildings)} buildings"})
    specs={f.id:fallback(f) for f in buildings}
    spec_dir=out/"architecture";spec_dir.mkdir(exist_ok=True)
    refs={}
    retriever=ImageRetriever(cache,out/"references")
    analyzer=VisionAnalyzer(args.vision_model,args.cache.parent/"vision") if args.vision_model else None
    named=[f for f in buildings if "name" in f.tags or "loc_name" in f.tags]
    def rank(f):
        aliases=" ".join(str(v) for k,v in f.tags.items() if k in ("name","loc_name","short_name","alt_name"))
        match=next((i for i,p in enumerate(args.priority) if p.casefold() in aliases.casefold()),999)
        return match,not bool(f.tags.get("wikidata")),f.geometry.centroid.distance(Point(0,0))/max(1,f.geometry.area**.25),f.id
    for f in sorted(named,key=rank)[:args.imagery_limit]:
        log.info("reference_retrieval",extra={"building_id":f.id,"detail":f.name})
        refs[f.id]=retriever.retrieve(f,args.campus)
        if analyzer and refs[f.id]:specs[f.id]=analyzer.analyze(f,specs[f.id],refs[f.id])
    for f in buildings:
        filename=f.id.replace("/","_")+".json"
        if args.spec_dir and (args.spec_dir/filename).exists():
            spec=Architecture.model_validate_json((args.spec_dir/filename).read_text(encoding="utf-8"))
            if spec.building_id!=f.id:raise ValueError(f"Architecture identity mismatch: {filename}")
            specs[f.id]=spec
        (spec_dir/filename).write_text(specs[f.id].model_dump_json(indent=2),encoding="utf-8")
    (out/"references.json").write_text(json.dumps({k:[r.model_dump() for r in v] for k,v in refs.items()},indent=2),encoding="utf-8")
    (out/"architecture.schema.json").write_text(json.dumps(Architecture.model_json_schema(),indent=2),encoding="utf-8")
    log.info("geometry_generation")
    scene=Generator(terrain,args.seed,args.detail,args.max_parts).generate(features,specs)
    export(scene,out,args.campus,args.studs_per_meter)
    map_svg(features,scene,out/"map.svg",args.radius,args.campus)
    attribution={"geographic_data":"© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright",
        "osm_snapshot":source["osm"].get("osm3s",{}),"campus_boundary":source["geocode"].get("geojson"),
        "elevation":"Mapzen/AWS Terrarium public elevation tiles; source datasets USGS/SRTM and others: https://github.com/tilezen/joerd/blob/master/docs/attribution.md" if args.elevation=="terrarium" else "USGS EPQS public domain" if args.elevation=="usgs" else "Flat synthetic fallback",
        "external_geojson":args.extra_attribution,
        "imagery":[r.model_dump(exclude={"local_path"}) for rs in refs.values() for r in rs],
        "upstream_osm_sources":sorted({f.tags["source"] for f in buildings if "source" in f.tags})}
    (out/"attribution.json").write_text(json.dumps(attribution,indent=2,ensure_ascii=False),encoding="utf-8")
    report={"campus":args.campus,"focus":args.focus or "automatic central green", "origin":{"lat":frame.lat,"lon":frame.lon},
        "radius_m":args.radius,"studs_per_m":args.studs_per_meter,"seed":args.seed,"features":len(features),
        "buildings":len(buildings),"parts":len(scene.parts),"terrain":{"provider":terrain.provider,"available":terrain.available,"datum_m":terrain.datum},
        "architecture_sources":{s:sum(a.source==s for a in specs.values()) for s in ("osm","external-gis","fallback","vision","reviewed-reference")},
        "reference_images":sum(len(v) for v in refs.values()),"cache_hits":cache.hits,"downloads":cache.misses,
        "vision":{"model":args.vision_model,"failure":analyzer.failure if analyzer else None},
        "generation_seconds":round(time.monotonic()-started,2),"scene_sha256":hashlib.sha256((out/"scene.json").read_bytes()).hexdigest(),
        "visual_verification":{"status":"unverified","reason":"Generation does not imply a renderer was run. See separate validation evidence if present."},
        "outputs":["campus.rbxlx","campus.rbxmx","default.project.json","scene.json","map.svg"],"warnings":scene.warnings}
    (out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    log.info("generation_complete",extra={"detail":f"{len(scene.parts)} parts -> {out/'campus.rbxlx'}"})
    return report


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        report=run(args)
        print(json.dumps(report,indent=2))
        return 0
    except (AcquisitionError,ValueError,OSError) as exc:
        logging.getLogger(__name__).error("generation_failed",extra={"detail":str(exc)})
        print(f"Generation failed: {exc}",file=sys.stderr)
        return 1
