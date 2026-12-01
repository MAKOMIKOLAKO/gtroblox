"""Create bounded, compact MCP payloads from a generated scene (no networking).

Load campus/importer.luau into Studio with execute_luau, then for each JSON batch:
_G.CampusImport(game:GetService('HttpService'):JSONDecode([==[...JSON...]==]))
The caller uses the Studio MCP connection it already owns; no HTTP allowlist needed.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from campus.packing import batches


def main():
    p=argparse.ArgumentParser();p.add_argument("scene",type=Path);p.add_argument("--size",type=int,default=1000);p.add_argument("--output",type=Path,default=Path("cache/studio-batches"))
    args=p.parse_args()
    if not 1<=args.size<=1000:p.error("size must be 1..1000")
    scene=json.loads(args.scene.read_text(encoding="utf-8"));args.output.mkdir(parents=True,exist_ok=True)
    count=0
    for count,batch in enumerate(batches(scene,args.size),1):
        (args.output/f"{count-1:04d}.json").write_text(json.dumps(batch,separators=(",",":")),encoding="utf-8")
    print(json.dumps({"batches":count,"parts":len(scene["parts"]),"directory":str(args.output)}))


if __name__=="__main__":main()
