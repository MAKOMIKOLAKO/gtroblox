"""Auditable top-down SVG; this is a map preview, not a Studio render."""
from __future__ import annotations
import html
from .ingest import polygons


def map_svg(features,scene,path,radius,campus):
    size=1400;scale=(size-80)/(2*radius)
    def xy(x,z):return 40+(x+radius)*scale,40+(z+radius)*scale
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size+80}" viewBox="0 0 {size} {size+80}">',
         '<rect width="100%" height="100%" fill="#172c32"/>',f'<text x="40" y="38" fill="#f5eddb" font-family="sans-serif" font-size="24">{html.escape(campus)} · geographic preview</text>',
         f'<g transform="translate(0 50)"><rect x="40" y="40" width="{size-80}" height="{size-80}" fill="#899c77"/>']
    building_ids={b["id"] for b in scene.buildings}
    for f in sorted(features,key=lambda f: f.id in building_ids):
        g=f.geometry;building=f.id in building_ids
        color="#bd9473" if building else "#76965b" if f.tags.get("landuse")=="grass" else "#a6afa1"
        for poly in polygons(g):
            commands=[]
            for ring in [poly.exterior,*poly.interiors]:
                coords=[xy(*p) for p in ring.coords]
                commands.append("M"+" L".join(f"{x:.2f},{y:.2f}" for x,y in coords)+" Z")
            out.append(f'<path d="{" ".join(commands)}" fill="{color}" stroke="#4b605c" stroke-width=".6" fill-rule="evenodd"><title>{html.escape(f.name)}</title></path>')
        if g.geom_type=="LineString" and f.tags.get("highway"):
            coords=[xy(*p) for p in g.coords]
            out.append(f'<polyline points="{" ".join(f"{x:.2f},{y:.2f}" for x,y in coords)}" fill="none" stroke="#e2d9bd" stroke-width="{2 if f.tags["highway"] in ("path","footway","pedestrian") else 5}"/>')
    for b in scene.buildings:
        if b["name"].startswith(("way/","relation/")):continue
        x,y=xy(b["centroid"][0],b["centroid"][2])
        name=html.escape(b["name"])
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="8" text-anchor="middle" fill="#142a30" font-family="sans-serif">{name[:55]}</text>')
    x,y=xy(scene.spawn[0],scene.spawn[2]);out.append(f'<circle cx="{x}" cy="{y}" r="7" fill="#f7cc5d" stroke="#173c49" stroke-width="3"/>')
    out.append('</g><text x="40" y="1460" font-family="sans-serif" fill="#e9e1cb" font-size="14">© OpenStreetMap contributors · ODbL 1.0 | north ↑ | exact local projection; procedural heights vary</text></svg>')
    path.write_text("\n".join(out),encoding="utf-8")
