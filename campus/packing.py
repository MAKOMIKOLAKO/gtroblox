"""Compact, bounded transport of immutable scene primitives to Studio."""


def batches(scene, size=1000):
    if not 1<=size<=1000:raise ValueError("Batch size must be 1..1000")
    for start in range(0,len(scene["parts"]),size):
        out={"studs_per_m":scene["studs_per_m"],"batch":start//size,"p":[]}
        tables={key:{} for key in ("models","names","colors","materials","rotations","shapes","texts")}
        def index(key,value):
            value=tuple(round(v,6) for v in value) if isinstance(value,list) else value
            table=tables[key]
            if value not in table:table[value]=len(table)+1
            return table[value]
        for p in scene["parts"][start:start+size]:
            out["p"].append([index("models",p["model"]),index("names",p["name"]),
                *[round(x,4) for x in p["pos"]],*[round(x,4) for x in p["size"]],
                index("colors",p["color"]),index("materials",p["material"]),index("rotations",p["rotation"]),
                index("shapes",p["shape"]),int(p["collide"]),index("texts",p.get("text",""))])
        out.update({k:list(t) for k,t in tables.items()})
        yield out
