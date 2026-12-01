"""Nominatim and Overpass acquisition, relation assembly, and portable snapshots."""
from __future__ import annotations
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import urllib.parse
from shapely import make_valid
from shapely.geometry import Point, Polygon, LineString, shape, mapping, box
from shapely.ops import polygonize, unary_union
from .cache import HttpCache, AcquisitionError
from .coordinates import LocalFrame

log = logging.getLogger(__name__)
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


@dataclass
class Feature:
    id: str
    tags: dict
    geometry: object

    @property
    def name(self):
        return self.tags.get("name", self.tags.get("name:en", self.id))


def polygons(geom):
    if geom.geom_type == "Polygon":
        return [geom] if geom.area > .05 else []
    if hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in polygons(g)]
    return []


def relation_geometry(element):
    """Assemble fragmented outer/inner ways; never fill courtyard holes."""
    rings = {"outer": [], "inner": []}
    for member in element.get("members", []):
        coords = [(p["lon"], p["lat"]) for p in member.get("geometry", []) if "lon" in p]
        role = member.get("role") or "outer"
        if len(coords) >= 2 and role in rings:
            rings[role].append(LineString(coords))
    outer = unary_union(list(polygonize(unary_union(rings["outer"])))) if rings["outer"] else Polygon()
    inner = unary_union(list(polygonize(unary_union(rings["inner"])))) if rings["inner"] else Polygon()
    return make_valid(outer.difference(inner))


def parse_elements(raw: dict, frame: LocalFrame, clip=None) -> list[Feature]:
    if raw.get("remark"):
        raise AcquisitionError("Overpass returned incomplete data: " + raw["remark"])
    features = []
    elements = raw.get("elements", [])
    relations = {e["id"]: relation_geometry(e) for e in elements if e["type"] == "relation" and e.get("tags", {}).get("type") == "multipolygon"}
    consumed = {m["ref"] for e in elements if e["id"] in relations and not relations[e["id"]].is_empty for m in e.get("members", []) if m.get("type") == "way"}
    for e in elements:
        tags = e.get("tags", {})
        if not tags or e["type"] == "way" and e["id"] in consumed:
            continue
        geom = None
        if e["type"] == "node" and "lon" in e:
            geom = Point(e["lon"], e["lat"])
        elif e["type"] == "relation":
            geom = relations.get(e["id"])
        elif e.get("geometry"):
            coords = [(p["lon"], p["lat"]) for p in e["geometry"] if "lon" in p]
            if len(coords) >= 4 and coords[0] == coords[-1] and ("highway" not in tags or tags.get("area") == "yes"):
                geom = make_valid(Polygon(coords))
            elif len(coords) >= 2:
                geom = LineString(coords)
        if geom is None or geom.is_empty:
            continue
        geom = frame.geometry(geom)
        if clip is not None:
            # Buildings retain whole footprints; linear/land features are clipped.
            if not geom.intersects(clip):
                continue
            if not ("building" in tags or "building:part" in tags):
                geom = make_valid(geom.intersection(clip))
        if not geom.is_empty:
            features.append(Feature(f"{e['type']}/{e['id']}", tags, geom))
    return sorted(features, key=lambda f: f.id)


def resolve(cache: HttpCache, campus: str):
    results = cache.json("https://nominatim.openstreetmap.org/search", {
        "q": campus, "format": "jsonv2", "polygon_geojson": 1, "addressdetails": 1, "limit": 5,
    })
    candidates = [r for r in results if r.get("type") in ("university", "college")]
    if not candidates:
        candidates = results
    if not candidates:
        raise AcquisitionError(f"University not found: {campus}. Add the city/country to disambiguate.")
    result = candidates[0]
    s, n, w, e = map(float, result["boundingbox"])
    if e - w > .3 or n - s > .3:
        raise AcquisitionError("Resolved area is too broad; add a campus or city to the query")
    return result


def overpass(cache: HttpCache, bounds):
    s, w, n, e = bounds
    bbox = f"{s:.7f},{w:.7f},{n:.7f},{e:.7f}"
    filters = ['nwr[building]', 'nwr["building:part"]', 'way[highway]', 'nwr[landuse]', 'nwr[leisure]',
               'nwr[natural]', 'nwr[amenity~"parking|bench|fountain"]', 'node[highway=street_lamp]']
    query = '[out:json][timeout:120];(' + ''.join(f'{f}({bbox});' for f in filters) + ');out geom;'
    errors = []
    for endpoint in OVERPASS:
        try:
            data = cache.json(endpoint, data=urllib.parse.urlencode({"data": query}).encode(), timeout=150)
            if "elements" not in data or data.get("remark"):
                raise AcquisitionError(data.get("remark", "No elements returned"))
            return data
        except AcquisitionError as exc:
            errors.append(str(exc))
            log.warning("overpass_endpoint_failed", extra={"source": endpoint})
    raise AcquisitionError("; ".join(errors))


def acquire(cache: HttpCache, campus: str, radius: float, focus: str | None, snapshot: Path | None = None):
    if snapshot:
        data = json.loads(snapshot.read_text(encoding="utf-8"))
        if data["campus"].casefold() != campus.casefold():
            raise AcquisitionError("Snapshot university does not match --campus")
        geocode, raw = data["geocode"], data["osm"]
    else:
        geocode = resolve(cache, campus)
        s, n, w, e = map(float, geocode["boundingbox"])
        # Expand point-like geocodes; cap acquisition to a campus-sized region.
        frame = LocalFrame(float(geocode["lat"]), float(geocode["lon"]))
        corners = [frame.unproject(x, z) for x in (-radius, radius) for z in (-radius, radius)]
        s = max(min(s, min(p[1] for p in corners)), float(geocode["lat"]) - .025)
        n = min(max(n, max(p[1] for p in corners)), float(geocode["lat"]) + .025)
        w = max(min(w, min(p[0] for p in corners)), float(geocode["lon"]) - .035)
        e = min(max(e, max(p[0] for p in corners)), float(geocode["lon"]) + .035)
        raw = overpass(cache, (s, w, n, e))
        data = {"campus": campus, "geocode": geocode, "osm": raw}
    initial = LocalFrame(float(geocode["lat"]), float(geocode["lon"]))
    candidates = parse_elements(raw, initial)
    if focus:
        matches = [f for f in candidates if focus.casefold() in f.name.casefold()]
        if not matches:
            raise AcquisitionError(f"Focus feature not found in downloaded campus: {focus}")
        center = max(matches, key=lambda f: f.geometry.area).geometry.representative_point()
    else:
        # Generic heuristic: a sizeable named central lawn/quad near the campus centre.
        lawns = [f for f in candidates if f.geometry.area > 400 and f.geometry.area < 80000 and
                 (f.tags.get("landuse") in ("grass", "village_green") or f.tags.get("leisure") in ("park", "garden")) and "name" in f.tags]
        # Open lawns are better orientation/spawn anchors than wooded parks/gardens.
        center = max(lawns, key=lambda f: (1.8 if f.tags.get("landuse") in ("grass","village_green") else 1) * f.geometry.area ** .5 / (100 + f.geometry.centroid.distance(Point(0, 0)))).geometry.representative_point() if lawns else Point(0, 0)
    lon, lat = initial.unproject(center.x, center.y)
    frame = LocalFrame(lat, lon)
    # The selected campus boundary is preserved as evidence; public features immediately
    # around it are retained within the explicit generation square for access continuity.
    clip = box(-radius, -radius, radius, radius)
    return data, frame, parse_elements(raw, frame, clip)


def save_features(features: list[Feature], path: Path):
    path.write_text(json.dumps({"type": "FeatureCollection", "coordinate_system": "local metres, x east, y south",
        "features": [{"type": "Feature", "id": f.id, "properties": f.tags, "geometry": mapping(f.geometry)} for f in features]}, indent=2), encoding="utf-8")


def read_geojson(path: Path, frame: LocalFrame) -> list[Feature]:
    """Explicit licensed university GIS/Overture GeoJSON adapter (WGS84)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("type") != "FeatureCollection":
        raise ValueError("Expected WGS84 GeoJSON FeatureCollection")
    result=[]
    for i,f in enumerate(data["features"]):
        if not f.get("geometry"):continue
        tags=dict(f.get("properties") or {})
        if tags.get("type") in ("building","building_part") or "num_floors" in tags or "names" in tags and "height" in tags:
            # Overture Buildings GeoJSON exports; caller supplies the actual release license.
            tags["building:part" if tags.get("type")=="building_part" else "building"]="yes"
            names=tags.get("names") or {}
            if isinstance(names,dict) and names.get("primary"):tags["name"]=names["primary"]
            for source,target in {"num_floors":"building:levels","roof_shape":"roof:shape","roof_height":"roof:height",
                                  "roof_color":"roof:colour","facade_color":"building:colour","facade_material":"building:material"}.items():
                if tags.get(source) is not None:tags[target]=str(tags[source])
        result.append(Feature(f"external/{f.get('id',tags.get('id',i))}",tags,frame.geometry(make_valid(shape(f["geometry"])))))
    return result
