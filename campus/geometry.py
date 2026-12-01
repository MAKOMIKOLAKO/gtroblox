"""Deterministic native Roblox primitive geometry, in metres.

Triangle-to-wedge frame construction adapts WorldLoader's MIT-licensed Triangle.lua.
See THIRD_PARTY_NOTICES.md. GEOS supplies constrained triangulation (including holes).
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
import hashlib
import math
import random
from shapely import constrained_delaunay_triangles
from shapely.geometry import Point, Polygon, LineString, box
from shapely.ops import split, unary_union
from .ingest import polygons, Feature
from .architecture import number


def add(a, b): return tuple(x+y for x,y in zip(a,b))
def sub(a, b): return tuple(x-y for x,y in zip(a,b))
def mul(a, s): return tuple(x*s for x in a)
def dot(a, b): return sum(x*y for x,y in zip(a,b))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def norm(a): return math.sqrt(dot(a,a))
def unit(a): return mul(a,1/norm(a))
IDENTITY = (1,0,0, 0,1,0, 0,0,1)


def matrix(x,y,z):
    # Roblox CFrame's 3x3 elements are row-major; axes are columns.
    return (x[0],y[0],z[0], x[1],y[1],z[1], x[2],y[2],z[2])


def triangles(poly):
    """Constrained Delaunay, as opposed to filtering a convex-hull triangulation."""
    for p in polygons(poly):
        for tri in constrained_delaunay_triangles(p).geoms:
            if tri.area > .001:
                yield list(tri.exterior.coords)[:3]


@dataclass
class Part:
    model: str
    name: str
    pos: tuple
    size: tuple
    color: str
    material: str = "SmoothPlastic"
    rotation: tuple = IDENTITY
    shape: str = "Block"
    collide: bool = True
    transparency: float = 0.0
    text: str = ""


@dataclass
class Scene:
    parts: list[Part] = field(default_factory=list)
    buildings: list[dict] = field(default_factory=list)
    spawn: tuple = (0, 5, 0)
    warnings: list[str] = field(default_factory=list)
    max_parts: int = 80000

    def part(self, model, name, pos, size, color, material="SmoothPlastic", rotation=IDENTITY,
             shape="Block", collide=True, transparency=0.0, text=""):
        if min(size) < .008:
            return
        if any(not math.isfinite(v) for v in (*pos, *size, *rotation)):
            raise ValueError("Non-finite geometry")
        if len(self.parts) >= self.max_parts:
            raise ValueError("Instance budget exceeded; reduce --radius or use --detail low")
        if max(size) > 570:
            raise ValueError("Primitive exceeds Roblox size limit; reduce terrain cell size")
        self.parts.append(Part(model, name, tuple(pos), tuple(size), color, material, tuple(rotation), shape, collide, transparency, text))

    def triangle(self, model, name, points, thickness, color, material="Concrete", collide=True):
        a,b,c = points
        ab,ac,bc = sub(b,a),sub(c,a),sub(c,b)
        abd,acd,bcd = dot(ab,ab),dot(ac,ac),dot(bc,bc)
        if abd > acd and abd > bcd:
            c,a = a,c
        elif acd > bcd and acd > abd:
            a,b = b,a
        ab,ac,bc = sub(b,a),sub(c,a),sub(c,b)
        normal = cross(ac,ab)
        if norm(normal) < 1e-7 or norm(bc) < 1e-7:
            return
        right = unit(normal)
        up = unit(cross(bc,right))
        back = unit(bc)
        height = abs(dot(ab,up))
        for endpoint,sign in ((b,1),(c,-1)):
            depth = abs(dot(sub(endpoint,a),back))
            if depth > .008:
                self.part(model,name,mul(add(a,endpoint),.5),(thickness,height,depth),color,material,
                          matrix(mul(right,sign),up,mul(back,sign)),"Wedge",collide)

    def polygon(self, model, name, poly, y, thickness, color, material="Concrete", collide=True):
        for tri in triangles(poly):
            points = [(x,y(x,z) if callable(y) else y,z) for x,z in tri]
            self.triangle(model,name,points,thickness,color,material,collide)

    def beam(self, model, name, a, b, width, height, color, material="Concrete", collide=True):
        direction = sub(b,a)
        if norm(direction) < .05:
            return
        x = unit(direction)
        z = unit(cross(x,(0,1,0)))
        y = unit(cross(z,x))
        self.part(model,name,mul(add(a,b),.5),(norm(direction)+.04,height,width),color,material,matrix(x,y,z),collide=collide)

    def dump(self):
        def clean(v):
            if isinstance(v,float): return round(v,6)
            if isinstance(v,dict): return {k:clean(x) for k,x in v.items()}
            if isinstance(v,(list,tuple)): return [clean(x) for x in v]
            return v
        return clean({"schema_version":"1.0", "units":"metres", "parts":[asdict(p) for p in self.parts],
                      "buildings":self.buildings,"spawn":self.spawn,"warnings":self.warnings})


class Generator:
    def __init__(self, terrain, seed=42, detail="medium", max_parts=80000):
        self.terrain,self.seed,self.detail = terrain,seed,detail
        self.scene = Scene(max_parts=max_parts)

    def rng(self, key):
        return random.Random(int.from_bytes(hashlib.sha256(f"{self.seed}:{key}".encode()).digest()[:8], "big"))

    def terrain_geometry(self):
        terrain = self.terrain
        n,r = len(terrain.grid)-1,terrain.radius
        step = 2*r/n
        for iz in range(n):
            for ix in range(n):
                x,z = -r+ix*step,-r+iz*step
                a=(x,terrain.grid[iz][ix],z)
                b=(x+step,terrain.grid[iz][ix+1],z)
                c=(x,terrain.grid[iz+1][ix],z+step)
                d=(x+step,terrain.grid[iz+1][ix+1],z+step)
                tile=f"Terrain/{ix//8}_{iz//8}"
                for tri in ((a,b,c),(b,d,c)):
                    up=unit(cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])))
                    if up[1]<0:up=mul(up,-1)
                    # DEM vertices describe the TOP, whereas wedges extrude around their
                    # mid-plane. Seat the shell below that plane so paths stay visible.
                    seated=[sub(vertex,mul(up,.6)) for vertex in tri]
                    self.scene.triangle(tile,"Ground",seated,1.2,"#86976b","Grass")
        # Deep foundation tiles close numerical cracks below the DEM shell.
        for x in range(math.floor(-r/200),math.ceil(r/200)):
            for z in range(math.floor(-r/200),math.ceil(r/200)):
                self.scene.part("Terrain/Foundation","Subsoil",(x*200+100,-5,z*200+100),(200,8,200),"#7a6b52","Ground")

    def roof(self, model, poly, spec, eave):
        sc = self.scene
        if spec.roof == "flat" or spec.roof_height < .1:
            sc.polygon(model,"Roof",poly,eave+.15,.3,spec.roof_color,"Concrete")
            return
        rectangle = list(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        origin=rectangle[0]
        axes=[sub(rectangle[1],origin),sub(rectangle[3],origin)]
        lengths=[norm(a) for a in axes]
        # Ridge follows the long axis; u spans the short axis.
        if lengths[0] > lengths[1]: axes.reverse();lengths.reverse()
        u,v=[unit(a) for a in axes]
        w,l=lengths
        def uv(x,z):
            d=sub((x,z),origin)
            return dot(d,u),dot(d,v)
        def world(a,b):return add(origin,add(mul(u,a),mul(v,b)))
        cutters=[]
        if spec.roof == "gabled":
            cutters=[LineString([world(w/2,-l),world(w/2,2*l)])]
            height=lambda x,z:eave+spec.roof_height*max(0,1-abs(2*uv(x,z)[0]/w-1))
        elif spec.roof == "skillion":
            height=lambda x,z:eave+spec.roof_height*uv(x,z)[0]/w
        else:
            # Four affine roof planes. Split at every equality, preserving concavities/holes.
            def h(x,z):
                a,b=uv(x,z)
                return eave+spec.roof_height*max(0,min(2*a/w,2*(w-a)/w,2*b/l,2*(l-b)/l))
            height=h
            cutters=[LineString([world(w/2,-l),world(w/2,2*l)]),LineString([world(-w,l/2),world(2*w,l/2)]),
                     LineString([world(-w,-l),world(2*w,2*l)]),LineString([world(-w,2*l),world(2*w,-l)])]
        pieces=[poly]
        for cutter in cutters:
            pieces=[p for piece in pieces for p in split(piece,cutter).geoms if p.area>.01]
        for piece in pieces:
            sc.polygon(model,"Roof",piece,height,.18,spec.roof_color,"Slate")
        # Gable-end triangles close the roof volume rather than leaving open ends.
        for ring in [poly.exterior,*poly.interiors]:
            coords=list(ring.coords)
            for a,b in zip(coords,coords[1:]):
                mid=mul(add(a,b),.5)
                top=height(*mid)
                if top>eave+.15:
                    sc.triangle(model,"RoofEnd",[(a[0],eave,a[1]),(b[0],eave,b[1]),(mid[0],top,mid[1])],.25,spec.facades[0].color,"Brick")

    def building(self, feature, spec, footprint=None):
        sc=self.scene
        model="Buildings/"+feature.id.replace("/","_")+" "+spec.name
        before=len(sc.parts)
        footprint=feature.geometry if footprint is None else footprint
        # Sub-metre simplification removes noisy survey vertices while retaining topology.
        footprint=footprint.simplify(.35,preserve_topology=True)
        original=max(polygons(feature.geometry),key=lambda p:p.area)
        center=original.representative_point()
        ground=self.terrain.height(center.x,center.y)
        # Foundations seat on terrain. Structure dimensions remain in surveyed metres.
        samples=[self.terrain.height(x,z) for x,z in original.exterior.coords]
        base=max(samples+[ground])+.12
        wall_height=spec.height-spec.min_height
        for poly in polygons(footprint):
            low=min(samples)-.8 if spec.min_height==0 else base+spec.min_height
            high=base+spec.height
            sc.polygon(model,"BuildingMass",poly,(low+high)/2,high-low,spec.facades[0].color,spec.facades[0].material)
            roof_poly=poly.buffer(spec.roof_overhang,join_style="mitre") if spec.roof_overhang else poly
            for roof_piece in polygons(roof_poly):self.roof(model,roof_piece,spec,base+spec.height)
            coords=list(poly.exterior.coords)
            perimeter=sum(math.dist(a,b) for a,b in zip(coords,coords[1:]))
            window_budget=70 if self.detail=="low" else 280 if spec.source in ("vision","reviewed-reference") else 120
            if math.hypot(center.x,center.y)>450 and spec.source not in ("vision","reviewed-reference"):
                window_budget=min(window_budget,60)
            # Detail is budgeted per building and distributed along its real edges.
            max_floors=min(spec.floors,12)
            for i,(a,b) in enumerate(zip(coords,coords[1:])):
                length=math.dist(a,b)
                if length<1.3:
                    continue
                fac=next((f for f in spec.facades if f.edge==i),spec.facades[0])
                dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                # Verify which side is outside; works for either ring winding.
                nx,nz=-dz,dx
                midpoint=mul(add(a,b),.5)
                if poly.contains(Point(midpoint[0]+nx*.2,midpoint[1]+nz*.2)):
                    nx,nz=-nx,-nz
                rot=matrix((dx,0,dz),(0,1,0),(-dz,0,dx))
                if fac.material!=spec.facades[0].material or fac.color!=spec.facades[0].color:
                    sc.part(model,"Facade",(midpoint[0]+nx*.08,base+spec.min_height+wall_height/2,midpoint[1]+nz*.08),
                            (length,wall_height,.16),fac.color,fac.material,rot)
                if fac.window_style!="none":
                    count=max(0,min(int(length/fac.window_spacing),int(window_budget*length/max(perimeter,1)/max_floors)))
                    for floor in range(min(fac.window_floor_start,max_floors),max_floors):
                        y=base+spec.min_height+(floor+.52)*wall_height/max_floors
                        for j in range(count):
                            t=(j+.5)/count
                            width=min(fac.window_width,length/count*.68)
                            if fac.window_style in ("ribbon","curtain"):
                                width=length/count*.94
                            wh=min(fac.window_height,wall_height/max_floors*.7)
                            sc.part(model,"Window",(a[0]+dx*length*t+nx*.14,y,a[1]+dz*length*t+nz*.14),
                                    (width,wh,.15),"#426878","Glass",rot,collide=False)
                if length>5:
                    for floor in (range(1,max_floors) if self.detail!="low" else [max_floors]):
                        sc.part(model,"Cornice",(midpoint[0]+nx*.14,base+spec.min_height+floor*wall_height/max_floors,midpoint[1]+nz*.14),
                                (length,.22,.4),"#d9cfb8","Concrete",rot,collide=False)
                    if fac.sunshade_depth:
                        for floor in range(1,max_floors+1):
                            offset=fac.sunshade_depth/2+.15
                            sc.part(model,"Sunshade",(midpoint[0]+nx*offset,base+spec.min_height+floor*wall_height/max_floors-.35,midpoint[1]+nz*offset),
                                    (length,.12,fac.sunshade_depth),"#aeb8b7","Metal",rot,collide=False)
                    for fin in range(fac.vertical_fins):
                        t=(fin+.5)/fac.vertical_fins
                        sc.part(model,"VerticalFin",(a[0]+dx*length*t+nx*.45,base+spec.min_height+wall_height/2,a[1]+dz*length*t+nz*.45),
                                (.16,wall_height,.9),"#c1c8c6","Metal",rot,collide=False)
                for column in range(fac.columns):
                    t=(column+.5)/max(1,fac.columns)
                    sc.part(model,"Column",(a[0]+dx*length*t+nx*.4,base+wall_height/2,a[1]+dz*length*t+nz*.4),
                            (.6,wall_height,.65),"#e2d8c0","Sandstone",rot)
                for entrance in spec.entrances:
                    entrance_edge=entrance.edge
                    if entrance_edge>=len(coords)-1:
                        entrance_edge=max(range(len(coords)-1),key=lambda edge:math.dist(coords[edge],coords[edge+1]))
                    if entrance_edge!=i:
                        continue
                    t=entrance.fraction
                    ex,ez=a[0]+dx*length*t,a[1]+dz*length*t
                    sc.part(model,"Door",(ex+nx*.18,base+1.5,ez+nz*.18),(min(length*.8,entrance.width),3,.22),"#2b4950","Glass",rot,collide=False)
                    if entrance.canopy:
                        sc.part(model,"Canopy",(ex+nx*1.1,base+3.3,ez+nz*1.1),(min(length,entrance.width+1.8),.2,2.5),"#586a6b","Metal",rot)
                    # Access ramp connects the raised foundation to adjacent DEM.
                    outer=(ex+nx*5,ez+nz*5)
                    sc.beam(model,"EntranceRamp",(ex,base+.05,ez),(outer[0],self.terrain.height(*outer)+.1,outer[1]),
                            entrance.width+.8,.18,"#cdc5af")
                    if spec.signage:
                        # Text goes on both faces of this plaque, no texture upload required.
                        sc.part(model,"Sign",(ex+nx*.45,base+spec.signage_height,ez+nz*.45),(min(14,length*.8),.9,.18),"#273f48","Metal",rot,collide=False,text=spec.signage)
            self.distinctive(model,poly,spec,base+spec.height)
        sc.buildings.append({"id":feature.id,"name":spec.name,"model":model,"centroid":[center.x,base,center.y],
            "height":spec.height,"floors":spec.floors,"area_m2":feature.geometry.area,
            "bounds_m":list(feature.geometry.bounds),"parts":len(sc.parts)-before,"architecture_source":spec.source,
            "confidence":spec.confidence,"roof":spec.roof})

    def distinctive(self,model,poly,spec,eave):
        sc=self.scene
        x0,z0,x1,z1=poly.bounds
        for f in spec.features:
            x,z=x0+f.x*(x1-x0),z0+f.z*(z1-z0)
            if not poly.contains(Point(x,z)):
                pt=poly.representative_point();x,z=pt.x,pt.y
            if f.kind in ("tower","cupola"):
                sc.part(model,f.kind,(x,eave+f.height/2,z),(f.width,f.height,f.width),spec.facades[0].color,spec.facades[0].material)
                for sx,sz in ((0,-1),(0,1),(-1,0),(1,0)):
                    sc.part(model,"TowerWindow",(x+sx*(f.width/2+.03),eave+f.height*.65,z+sz*(f.width/2+.03)),
                            (f.width*.4 if not sx else .1,f.height*.35,.1 if not sx else f.width*.4),"#334c57","Glass",collide=False)
                roof_poly=box(x-f.width*.6,z-f.width*.6,x+f.width*.6,z+f.width*.6)
                self.roof(model,roof_poly,spec.model_copy(update={"roof":"pyramidal","roof_height":f.width*.65}),eave+f.height)
            elif f.kind=="spire":
                for tri in [((x-f.width/2,z-f.width/2),(x+f.width/2,z-f.width/2)),
                            ((x+f.width/2,z-f.width/2),(x+f.width/2,z+f.width/2)),
                            ((x+f.width/2,z+f.width/2),(x-f.width/2,z+f.width/2)),
                            ((x-f.width/2,z+f.width/2),(x-f.width/2,z-f.width/2))]:
                    sc.triangle(model,"Spire",[(tri[0][0],eave,tri[0][1]),(tri[1][0],eave,tri[1][1]),(x,eave+f.height,z)],.15,spec.roof_color,"Slate")
            elif f.kind=="parapet":
                for a,b in zip(list(poly.exterior.coords),list(poly.exterior.coords)[1:]):
                    sc.beam(model,"Parapet",(a[0],eave+.5,a[1]),(b[0],eave+.5,b[1]),.4,1,spec.facades[0].color)
            elif f.kind=="clock":
                sc.part(model,"ClockFace",(x,eave+f.height,z),(f.width,f.width,.2),"#f6efda","SmoothPlastic",collide=False,text="XII · III · VI · IX")
            elif f.kind=="arcade":
                for j in range(max(2,int(f.width/2))):
                    sc.part(model,"ArcadeColumn",(x-f.width/2+j*2,eave-f.height/2,z),(.5,f.height,.5),"#d3c4a6","Sandstone")
            elif f.kind=="roof_garden":
                garden=poly.intersection(box(x-f.width/2,z-f.width/2,x+f.width/2,z+f.width/2))
                sc.polygon(model,"RoofGarden",garden,eave+.4,.25,"#79945e","Grass",False)
                for dx,dz in ((-1,-1),(-1,1),(1,-1),(1,1)):
                    px,pz=x+dx*f.width*.32,z+dz*f.width*.32
                    if garden.contains(Point(px,pz)):
                        sc.part(model,"RoofPlanter",(px,eave+.65,pz),(2,.7,2),"#d3ccb8","Concrete",collide=False)
                        sc.part(model,"RoofShrub",(px,eave+1.3,pz),(1.8,1.3,1.8),"#577c4a","Grass",shape="Ball",collide=False)

    def tree(self,key,x,z):
        sc=self.scene;rng=self.rng(key)
        y=self.terrain.height(x,z);h=rng.uniform(5,9)
        model="Vegetation/"+str(int(x)//100)+"_"+str(int(z)//100)
        sc.part(model,"Trunk",(x,y+h*.32,z),(.55,h*.64,.55),"#7c6247","Wood")
        color=rng.choice(["#547b56","#67894e","#749455","#48735c"])
        sc.part(model,"Canopy",(x,y+h*.78,z),(h*.65,h*.7,h*.65),color,"Grass",shape="Ball",collide=False)

    def features(self,features,building_union):
        sc=self.scene
        paths=[];green=[]
        for f in features:
            tags,g=f.tags,f.geometry
            if "building" in tags or "building:part" in tags:
                continue
            if tags.get("highway") and g.geom_type in ("LineString","MultiLineString") and not tags.get("indoor") and tags.get("tunnel")!="yes":
                highway=tags["highway"]
                if highway in ("proposed","construction","corridor"):
                    continue
                walk=highway in ("footway","path","pedestrian","steps","cycleway")
                width=number(tags.get("width"),2.4 if walk else 5 if highway=="service" else 7)
                width=max(1.2,min(width,30))
                paths.append(g.buffer(width/2+1))
                lines=[g] if g.geom_type=="LineString" else list(g.geoms)
                for line in lines:
                    count=max(1,math.ceil(line.length/10))
                    for j in range(count):
                        a=line.interpolate(j/count,normalized=True);b=line.interpolate((j+1)/count,normalized=True)
                        if a.distance(b)<.1:continue
                        model="Paths/"+f.id.replace("/","_")
                        color="#d2c8b0" if walk else "#646d70"
                        # Mapped separate sidewalks are preserved; infer only explicit sidewalk tags.
                        if not walk and any(tags.get(t) in ("yes","both","left","right") for t in ("sidewalk","sidewalk:both")):
                            sc.beam(model,"Sidewalk",(a.x,self.terrain.height(a.x,a.y)+.1,a.y),(b.x,self.terrain.height(b.x,b.y)+.1,b.y),width+3,.22,"#bdb7a8")
                        sc.beam(model,"Path" if walk else "Road",(a.x,self.terrain.height(a.x,a.y)+.22,a.y),(b.x,self.terrain.height(b.x,b.y)+.22,b.y),width,.2,color,"Concrete" if walk else "Asphalt")
            elif g.geom_type in ("Polygon","MultiPolygon"):
                is_green=tags.get("landuse") in ("grass","meadow","forest","village_green") or tags.get("leisure") in ("park","garden") or tags.get("natural") in ("wood","grassland","scrub")
                if is_green:green.append(f)
                color="#789b61" if is_green else "#bcb9aa" if tags.get("amenity")=="parking" else "#518a6c" if tags.get("leisure")=="pitch" else "#b8c3c5" if tags.get("natural")=="water" else None
                if color:
                    # Split land surfaces into DEM cells to follow the same piecewise planes.
                    n=len(self.terrain.grid)-1;step=2*self.terrain.radius/n
                    for poly in polygons(g):
                        poly=poly.simplify(.35,preserve_topology=True)
                        x0,z0,x1,z1=poly.bounds
                        for ix in range(math.floor((x0+self.terrain.radius)/step),math.ceil((x1+self.terrain.radius)/step)):
                            for iz in range(math.floor((z0+self.terrain.radius)/step),math.ceil((z1+self.terrain.radius)/step)):
                                x=-self.terrain.radius+ix*step;z=-self.terrain.radius+iz*step
                                clipped=poly.intersection(box(x,z,x+step,z+step))
                                # Clip each half to ensure no triangle crosses the terrain diagonal.
                                for half in (Polygon([(x,z),(x+step,z),(x,z+step)]),Polygon([(x+step,z),(x+step,z+step),(x,z+step)])):
                                    sc.polygon("Land/"+f.id.replace("/","_"),"Surface",clipped.intersection(half),lambda x,z:self.terrain.height(x,z)+.08,.08,color,"Grass" if is_green else "Concrete",False)
            elif g.geom_type=="Point":
                x,z=g.x,g.y
                if tags.get("natural")=="tree":self.tree(f.id,x,z)
                elif tags.get("amenity")=="bench":self.bench(x,z)
                elif tags.get("highway")=="street_lamp":self.lamp(x,z)
        obstacles=unary_union([building_union.buffer(2),*paths])
        trees=0
        for f in green:
            rng=self.rng(f.id);poly=f.geometry
            x0,z0,x1,z1=poly.bounds
            count=min(60,int(poly.area/(650 if self.detail=="low" else 330)))
            for j in range(count*5):
                if count<=0 or trees>=1500:break
                x,z=rng.uniform(x0,x1),rng.uniform(z0,z1);p=Point(x,z)
                if poly.contains(p) and not obstacles.contains(p):
                    self.tree(f.id+str(j),x,z);count-=1;trees+=1
        return paths

    def bench(self,x,z):
        y=self.terrain.height(x,z);sc=self.scene
        sc.part("Props/Benches","Seat",(x,y+.5,z),(1.9,.15,.65),"#8e7456","WoodPlanks")
        sc.part("Props/Benches","Back",(x,y+.9,z+.3),(1.9,.8,.12),"#8e7456","WoodPlanks")
        for dx in (-.7,.7):sc.part("Props/Benches","Leg",(x+dx,y+.25,z),(.12,.5,.55),"#475357","Metal")

    def lamp(self,x,z):
        y=self.terrain.height(x,z);sc=self.scene
        sc.part("Props/Lights","Pole",(x,y+2.7,z),(.16,5.4,.16),"#3d4b50","Metal")
        sc.part("Props/Lights","Lantern",(x,y+5.55,z),(.65,.4,.65),"#ffedb2","Neon",collide=False)

    def generate(self,features,specs):
        self.terrain_geometry()
        buildings=[f for f in features if f.id in specs]
        union=unary_union([f.geometry for f in buildings])
        paths=self.features(features,union)
        parts=[f for f in buildings if f.tags.get("building:part") not in (None,"no")]
        for f in buildings:
            footprint=f.geometry
            if "building" in f.tags and not f.tags.get("building:part"):
                contained=[p.geometry for p in parts if p.id!=f.id and f.geometry.buffer(.2).covers(p.geometry)]
                if contained:
                    footprint=footprint.difference(unary_union(contained))
            self.building(f,specs[f.id],footprint)
        # Choose a walkable outdoor path close to the focus, clear of buildings.
        candidates=[]
        for f in features:
            if f.tags.get("highway") in ("footway","path","pedestrian") and f.geometry.geom_type=="LineString":
                p=f.geometry.interpolate(.5,normalized=True)
                if not union.buffer(3).contains(p):candidates.append(p)
        p=min(candidates,key=lambda p:p.distance(Point(0,0))) if candidates else Point(0,0)
        if union.buffer(4).contains(p):
            for r in range(10,int(self.terrain.radius),10):
                found=[Point(r*math.cos(a),r*math.sin(a)) for a in range(12) if not union.buffer(4).contains(Point(r*math.cos(a),r*math.sin(a)))]
                if found:p=found[0];break
            else:raise ValueError("Could not find a safe outdoor spawn")
        y=self.terrain.height(p.x,p.y)
        sc=self.scene
        sc.spawn=(p.x,y+.65,p.y)
        sc.part("CampusEntry","CampusSpawn",sc.spawn,(3.5,.4,3.5),"#c7aa62",shape="Spawn")
        self.bench(p.x+5,p.y+3)
        self.lamp(p.x-4,p.y+3)
        return sc
