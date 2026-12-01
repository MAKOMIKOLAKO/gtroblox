"""Import and render a generated scene through the official Studio MCP server."""
import sys
from pathlib import Path
if Path('.vendor').exists():sys.path.insert(0,str(Path('.vendor').resolve()))
import argparse
import json
import math
import hashlib
from campus.studio import StudioClient, import_scene


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene",type=Path,required=True)
    p.add_argument("--mcp-config",type=Path,required=True)
    p.add_argument("--mcp-server",default="Roblox_Studio")
    p.add_argument("--studio-id")
    p.add_argument("--output",type=Path)
    p.add_argument("--building-id",action="append",default=[])
    p.add_argument("--capture-only",action="store_true")
    p.add_argument("--replace",action="store_true",help="Replace only a tagged CampusToRoblox preview model")
    args=p.parse_args();scene=json.loads(args.scene.read_text(encoding="utf-8"))
    out=args.output or args.scene.parent/"validation";out.mkdir(parents=True,exist_ok=True)
    client=StudioClient.from_config(args.mcp_config,args.mcp_server)
    try:
        studios=client.studios()
        if not studios:raise ValueError("No Studio connection available")
        sid=args.studio_id or studios[0]["id"]
        if sid not in [s["id"] for s in studios]:raise ValueError("Requested Studio is not connected")
        if not args.capture_only:import_scene(client,sid,scene,args.replace)
        targets=[b for b in scene["buildings"] if not args.building_id or b["id"] in args.building_id]
        if not args.building_id:targets=sorted(targets,key=lambda b:b["area_m2"],reverse=True)[:6]
        scale=scene["studs_per_m"];captures=[]
        for b in targets:
            x,y,z=b["centroid"];target=[x*scale,(y+b["height"]*.55)*scale,z*scale]
            bounds=b["bounds_m"];distance=max(55,(bounds[2]-bounds[0]+bounds[3]-bounds[1])*.7)
            for view,(dx,dz) in enumerate(((-1,1),(1,-1))):
                camera=[target[0]+dx*distance*scale,target[1]+distance*.6*scale,target[2]+dz*distance*scale]
                path=client.capture(sid,out/(b["id"].replace("/","_")+f"-view-{view}"),camera,target)
                captures.append({"building_id":b["id"],"image":str(path),"camera":camera,"target":target})
        report={"status":"rendered","inspected":False,"studio_id":sid,"imported_parts":len(scene["parts"]) if not args.capture_only else None,
                "scene_sha256":hashlib.sha256(args.scene.read_bytes()).hexdigest(),"capture_only":args.capture_only,
                "captures":captures,"note":"Captured viewpoints do not establish similarity or acceptance. Inspect and/or evaluate against licensed references."}
        (out/"render-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps({"event":"render_complete","views":len(captures),"report":str(out/"render-report.json")}))
    finally:client.close()


if __name__=="__main__":main()
