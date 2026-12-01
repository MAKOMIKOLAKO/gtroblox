"""Portable XML export plus a Rojo project and a shared Studio importer."""
from __future__ import annotations
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

MATERIALS={"Plastic":256,"SmoothPlastic":272,"Neon":288,"Wood":512,"WoodPlanks":528,"Slate":800,
           "Concrete":816,"Brick":848,"Sandstone":912,"Metal":1088,"Grass":1280,"Ground":1360,"Asphalt":1376,"Glass":1568}


def prop(parent,tag,name,value):
    node=ET.SubElement(parent,tag,{"name":name})
    node.text=str(value)
    return node


def item(parent,cls,name):
    node=ET.SubElement(parent,"Item",{"class":cls})
    props=ET.SubElement(node,"Properties")
    prop(props,"string","Name",name)
    return node,props


def vector(props,name,values):
    node=ET.SubElement(props,"Vector3",{"name":name})
    for k,v in zip("XYZ",values):ET.SubElement(node,k).text=format(v,".9g")


def color(props,name,value):
    node=ET.SubElement(props,"Color3",{"name":name})
    for k,i in zip("RGB",(1,3,5)):ET.SubElement(node,k).text=str(int(value[i:i+2],16)/255)


def cframe(props,pos,rotation,scale,name="CFrame"):
    node=ET.SubElement(props,"CoordinateFrame",{"name":name})
    for k,v in zip(["X","Y","Z"],[x*scale for x in pos]):ET.SubElement(node,k).text=format(v,".9g")
    for i,v in enumerate(rotation):ET.SubElement(node,f"R{i//3}{i%3}").text=format(v,".9g")


def overview_camera(scene):
    pos=(-160,scene.spawn[1]+170,240)
    target=(0,scene.spawn[1]+10,0)
    def normalized(v):
        length=math.sqrt(sum(x*x for x in v));return tuple(x/length for x in v)
    back=normalized(tuple(a-b for a,b in zip(pos,target)))
    right=normalized((back[2],0,-back[0]))
    up=(back[1]*right[2]-back[2]*right[1],back[2]*right[0]-back[0]*right[2],back[0]*right[1]-back[1]*right[0])
    rotation=(right[0],up[0],back[0],right[1],up[1],back[1],right[2],up[2],back[2])
    return pos,target,rotation


def plaque(parent,text):
    for face in (2,5):  # Back / Front
        gui,p=item(parent,"SurfaceGui","Signage")
        prop(p,"token","Face",face)
        prop(p,"float","PixelsPerStud",32)
        prop(p,"token","SizingMode",1)
        label,lp=item(gui,"TextLabel","Text")
        prop(lp,"string","Text",text)
        prop(lp,"bool","TextScaled","true")
        prop(lp,"float","BackgroundTransparency",1)
        color(lp,"TextColor3","#f8efcf")
        size=ET.SubElement(lp,"UDim2",{"name":"Size"})
        for k,v in (("XS",1),("XO",0),("YS",1),("YO",0)):ET.SubElement(size,k).text=str(v)


def world(parent,scene,scale):
    root,rp=item(parent,"Model","Campus")
    models={"":root}
    for part in scene.parts:
        prefix=""
        for piece in part.model.split("/"):
            next_prefix=prefix+"/"+piece
            if next_prefix not in models:
                models[next_prefix],mp=item(models[prefix],"Model",piece)
                if prefix:
                    prop(mp,"token","ModelStreamingMode",1) # Atomic
            prefix=next_prefix
        cls="WedgePart" if part.shape=="Wedge" else "SpawnLocation" if part.shape=="Spawn" else "Part"
        node,p=item(models[prefix],cls,part.name)
        for name,value in (("Anchored",True),("CanCollide",part.collide),("CanQuery",part.collide),("CanTouch",False),("CastShadow",part.name not in ("Window","Cornice","Surface"))):
            prop(p,"bool",name,str(value).lower())
        vector(p,"size",[v*scale for v in part.size])
        cframe(p,part.pos,part.rotation,scale)
        color(p,"Color",part.color)
        prop(p,"token","Material",MATERIALS.get(part.material,272))
        prop(p,"float","Transparency",part.transparency)
        prop(p,"token","TopSurface",0)
        prop(p,"token","BottomSurface",0)
        if part.shape=="Ball":prop(p,"token","shape",0)
        if part.shape=="Spawn":
            prop(p,"bool","Neutral","true")
            prop(p,"int","Duration",0)
        if part.text:plaque(node,part.text)
    return root


def write_xml(root,path):
    ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)


def export(scene,out:Path,campus:str,scale:float):
    manifest=scene.dump()
    manifest.update({"campus":campus,"studs_per_m":scale,"attribution":"© OpenStreetMap contributors · ODbL 1.0"})
    (out/"scene.json").write_text(json.dumps(manifest,separators=(",",":"),ensure_ascii=False),encoding="utf-8")
    model=ET.Element("roblox",{"version":"4"})
    world(model,scene,scale)
    write_xml(model,out/"campus.rbxmx")
    place=ET.Element("roblox",{"version":"4"})
    ws,wp=item(place,"Workspace","Workspace")
    prop(wp,"bool","StreamingEnabled","true")
    prop(wp,"int","StreamingMinRadius",128)
    prop(wp,"int","StreamingTargetRadius",768)
    prop(wp,"float","Gravity",196.2)
    world(ws,scene,scale)
    camera_pos,camera_target,camera_rotation=overview_camera(scene)
    camera,cp=item(ws,"Camera","Camera")
    camera.set("referent","CampusCamera")
    prop(wp,"Ref","CurrentCamera","CampusCamera")
    cframe(cp,camera_pos,camera_rotation,scale)
    cframe(cp,camera_target,(1,0,0,0,1,0,0,0,1),scale,"Focus")
    prop(cp,"float","FieldOfView",70)
    lighting,lp=item(place,"Lighting","Lighting")
    prop(lp,"float","ClockTime",14)
    prop(lp,"float","Brightness",2.5)
    prop(lp,"bool","GlobalShadows","true")
    prop(lp,"float","EnvironmentDiffuseScale",.6)
    prop(lp,"float","EnvironmentSpecularScale",.5)
    color(lp,"Ambient","#8d97a7")
    color(lp,"OutdoorAmbient","#a9b3be")
    atmosphere,ap=item(lighting,"Atmosphere","CampusAtmosphere")
    prop(ap,"float","Density",.12)
    prop(ap,"float","Haze",.4)
    color(ap,"Color","#c8dcea")
    player,pp=item(place,"StarterPlayer","StarterPlayer")
    prop(pp,"float","CharacterWalkSpeed",20)
    prop(pp,"float","CameraMaxZoomDistance",180)
    sg,sgp=item(place,"StarterGui","StarterGui")
    client=Path(__file__).with_name("runtime.client.luau").read_text(encoding="utf-8").replace("__CAMPUS_NAME_JSON__",json.dumps(campus))
    script,sp=item(sg,"LocalScript","CampusGuide")
    prop(sp,"ProtectedString","Source",client)
    write_xml(place,out/"campus.rbxlx")
    (out/"CampusGuide.client.luau").write_text(client,encoding="utf-8")
    (out/"default.project.json").write_text(json.dumps({"name":"CampusToRoblox","tree":{"$className":"DataModel",
        "Workspace":{"$className":"Workspace","$properties":{"StreamingEnabled":True,"StreamingMinRadius":128,"StreamingTargetRadius":768},
            "Camera":{"$className":"Camera","$properties":{"CFrame":[*[v*scale for v in camera_pos],*camera_rotation],
                "Focus":[*[v*scale for v in camera_target],1,0,0,0,1,0,0,0,1],"FieldOfView":70}},
            "Campus":{"$path":"campus.rbxmx"}},
        "Lighting":{"$className":"Lighting","$properties":{"ClockTime":14,"Brightness":2.5,"GlobalShadows":True,
            "Ambient":[141/255,151/255,167/255],"OutdoorAmbient":[169/255,179/255,190/255]},
            "CampusAtmosphere":{"$className":"Atmosphere","$properties":{"Density":.12,"Haze":.4,"Color":[200/255,220/255,234/255]}}},
        "StarterPlayer":{"$className":"StarterPlayer","$properties":{"CharacterWalkSpeed":20,"CameraMaxZoomDistance":180}},
        "StarterGui":{"$className":"StarterGui","CampusGuide":{"$path":"CampusGuide.client.luau"}}}},indent=2),encoding="utf-8")
    (out/"ImportCampus.luau").write_text(Path(__file__).with_name("importer.luau").read_text(encoding="utf-8"),encoding="utf-8")
    return manifest
