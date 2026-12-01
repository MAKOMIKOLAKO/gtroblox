"""Bounded Studio character/collision smoke test of an imported campus preview."""
import sys
from pathlib import Path
vendor=Path(__file__).parent/'.vendor'
if vendor.exists():sys.path.insert(0,str(vendor))
import argparse
import json
import time
from campus.studio import StudioClient


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mcp-config',type=Path,required=True)
    p.add_argument('--studio-id')
    p.add_argument('--output',type=Path,default=Path('output/playtest'))
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    client=StudioClient.from_config(args.mcp_config)
    sid=args.studio_id or client.studios()[0]['id']
    started=False
    try:
        client.execute(sid,"local m=workspace:FindFirstChild('CampusToRobloxPreview');assert(m and m:GetAttribute('GeneratedBy')=='CampusToRoblox/0.1','Import a campus preview first');return true")
        client.call('start_stop_play',{'studio_id':sid,'is_start':True});started=True
        ready=False
        for _ in range(30):
            time.sleep(1)
            state=client.execute(sid,"local p=game:GetService('Players'):GetPlayers()[1];return p and p.Character and p.Character:FindFirstChild('HumanoidRootPart')~=nil or false",'Server')
            if state is True:ready=True;break
        if not ready:raise RuntimeError('Character did not spawn within 30 seconds')
        client.execute(sid,"local p=game:GetService('Players'):GetPlayers()[1];local spawn=workspace.CampusToRobloxPreview:FindFirstChild('CampusSpawn',true);assert(spawn,'Campus spawn missing');p.RespawnLocation=spawn;p.Character:PivotTo(spawn.CFrame+Vector3.new(0,5,0));return true",'Server')
        time.sleep(2)
        before=client.execute(sid,"""
local p=game:GetService('Players').LocalPlayer
local c=p.Character;local root=c.HumanoidRootPart;local h=c:FindFirstChildOfClass('Humanoid')
local params=RaycastParams.new();params.FilterType=Enum.RaycastFilterType.Include
params.FilterDescendantsInstances={workspace.CampusToRobloxPreview}
local hit=workspace:Raycast(root.Position,Vector3.new(0,-30,0),params)
_G.CampusTestStart=root.Position;h.WalkSpeed=20
local direction=Vector3.new(22,0,0)
for _,d in {Vector3.new(22,0,0),Vector3.new(-22,0,0),Vector3.new(0,0,22),Vector3.new(0,0,-22)} do
 if not workspace:Raycast(root.Position,d,params) then direction=d;break end
end
h:MoveTo(root.Position+direction)
return {health=h.Health,ground=hit and hit.Instance.Name or '',x=root.Position.X,y=root.Position.Y,z=root.Position.Z}
""",'Client')
        time.sleep(2)
        after=client.execute(sid,"""
local c=game:GetService('Players').LocalPlayer.Character
local root=c.HumanoidRootPart;local h=c:FindFirstChildOfClass('Humanoid')
local delta=root.Position-_G.CampusTestStart
local start=root.Position.Y;h.Jump=true
local peak=start
for i=1,8 do task.wait(.08);peak=math.max(peak,root.Position.Y) end
local cam=workspace.CurrentCamera;cam.CameraType=Enum.CameraType.Scriptable
cam.CFrame=CFrame.lookAt(root.Position+Vector3.new(-24,15,24),root.Position+Vector3.new(10,5,-10))
return {health=h.Health,displacement=Vector3.new(delta.X,0,delta.Z).Magnitude,vertical_delta=delta.Y,jump_rise=peak-start,
 x=root.Position.X,y=root.Position.Y,z=root.Position.Z,humanoid_state=h:GetState().Name}
""",'Client')
        if not isinstance(before,dict) or not isinstance(after,dict):raise RuntimeError('Invalid Studio test response')
        screenshot=client.capture(sid,args.output/'character',None,None)
        passed=bool(before['ground']) and after['health']>0 and after['displacement']>=12 and after['jump_rise']>=2 and abs(after['vertical_delta'])<10
        report={'passed':passed,'before':before,'after':after,'screenshot':str(screenshot),
                'criteria':{'ground_hit_required':True,'minimum_walk_studs':12,'minimum_jump_rise_studs':2,'max_vertical_drift_studs':10},
                'note':'Actual Studio character smoke test. No sustained FPS or device profiling was performed.'}
        (args.output/'playtest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
        return 0 if passed else 1
    finally:
        if started:client.call('start_stop_play',{'studio_id':sid,'is_start':False})
        client.close()


if __name__=='__main__':raise SystemExit(main())
