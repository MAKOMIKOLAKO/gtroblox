"""Rebuild XML/project/runtime files from an existing immutable scene manifest."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'.vendor'))
import argparse
import json
from campus.geometry import Part,Scene
from campus.export import export

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('scene',type=Path);args=p.parse_args()
    data=json.loads(args.scene.read_text(encoding='utf-8'))
    scene=Scene(parts=[Part(**p) for p in data['parts']],buildings=data['buildings'],spawn=tuple(data['spawn']),warnings=data['warnings'])
    export(scene,args.scene.parent,data['campus'],data['studs_per_m'])
    print('Re-exported XML/project from the existing scene geometry')
