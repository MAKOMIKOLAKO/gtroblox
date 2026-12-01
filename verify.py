"""Run a bounded render/evaluate/regenerate loop with explicit executable adapters."""
import sys
from pathlib import Path
vendor=Path(__file__).parent/'.vendor'
if vendor.exists():sys.path.insert(0,str(vendor))
import argparse
import json
from shapely.geometry import shape
from shapely.ops import unary_union
from campus.cache import HttpCache
from campus.coordinates import LocalFrame
from campus.evaluation import feedback_loop
from campus.schema import Architecture
from campus.ingest import Feature
from campus.geometry import Generator,Scene,Part
from campus.terrain import Elevation
from campus.export import export


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--building-id',required=True)
    p.add_argument('--render-command-json',required=True,help='JSON argv array; request path is appended')
    p.add_argument('--evaluate-command-json',required=True)
    p.add_argument('--max-iterations',type=int,default=2)
    args=p.parse_args();out=args.project
    data=json.loads((out/'scene.json').read_text(encoding='utf-8'))
    report=json.loads((out/'report.json').read_text(encoding='utf-8'))
    features=json.loads((out/'features.geojson').read_text(encoding='utf-8'))['features']
    feature=next(Feature(f['id'],f['properties'],shape(f['geometry'])) for f in features if f['id']==args.building_id)
    info=next(b for b in data['buildings'] if b['id']==feature.id)
    specpath=out/'architecture'/(feature.id.replace('/','_')+'.json')
    spec=Architecture.model_validate_json(specpath.read_text(encoding='utf-8'))
    terrain=Elevation(LocalFrame(**report['origin']),HttpCache(out/'evaluation-cache',offline=True))
    terrain.prepare(report['radius_m'],snapshot=json.loads((out/'elevation.json').read_text(encoding='utf-8')))
    footprint=feature.geometry
    if 'building' in feature.tags and not feature.tags.get('building:part'):
        children=[shape(f['geometry']) for f in features if f['properties'].get('building:part') and
                  feature.geometry.buffer(.2).covers(shape(f['geometry']))]
        if children:footprint=footprint.difference(unary_union(children))
    def regenerate(updated):
        generator=Generator(terrain,report['seed'])
        generator.scene=Scene(parts=[Part(**part) for part in data['parts'] if part['model']!=info['model']],
            buildings=[b for b in data['buildings'] if b['id']!=feature.id],spawn=tuple(data['spawn']))
        generator.building(feature,updated,footprint)
        export(generator.scene,out,data['campus'],data['studs_per_m'])
        specpath.write_text(updated.model_dump_json(indent=2),encoding='utf-8')
    commands=[json.loads(args.render_command_json),json.loads(args.evaluate_command_json)]
    if any(not isinstance(c,list) or not c or not all(isinstance(v,str) for v in c) for c in commands):p.error('Commands must be nonempty JSON argv arrays')
    updated,history=feedback_loop(spec,out/'evaluation'/feature.id.replace('/','_'),*commands,regenerate=regenerate,
        max_iterations=args.max_iterations,context={'scene_path':str((out/'scene.json').resolve()),'references_path':str((out/'references.json').resolve())})
    # Update the run report rather than leaving a stale fingerprint after geometry edits.
    import hashlib
    report['scene_sha256']=hashlib.sha256((out/'scene.json').read_bytes()).hexdigest()
    report['parts']=len(json.loads((out/'scene.json').read_text(encoding='utf-8'))['parts'])
    report['visual_verification']={'status':history[-1]['status'],'building_id':feature.id,'iterations':len(history)}
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'status':history[-1]['status'],'iterations':len(history),'building_id':feature.id}))


if __name__=='__main__':main()
