"""Bounded vision inference; deterministic, metadata-first fallback."""
from __future__ import annotations
import base64
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import urllib.error
import urllib.request
from .schema import Architecture, Facade, Entrance
from .ingest import polygons

log = logging.getLogger(__name__)


def number(value, default=0.0):
    if value is None:
        return default
    match = re.search(r"[-+]?\d+(?:\.\d+)?", str(value).replace(",", "."))
    if not match:
        return default
    result = float(match.group())
    if any(u in str(value).lower() for u in ("ft", "feet", "'")):
        result *= .3048
    return result if math.isfinite(result) else default


def fallback(feature) -> Architecture:
    tags = feature.tags
    area = feature.geometry.area
    roof = tags.get("roof:shape", "flat")
    roof = roof if roof in ("flat", "gabled", "hipped", "pyramidal", "skillion") else "flat"
    roof_height = min(30,max(0,number(tags.get("roof:height"), 2.5)))
    explicit_floors = number(tags.get("building:levels"))
    height = number(tags.get("height"), explicit_floors * 3.8 if explicit_floors else 11.4 if area > 600 else 7.6)
    height = min(250, max(2, height))
    # OSM height includes the roof; the procedural schema stores eave height.
    if number(tags.get("height"))>0 and roof!="flat":
        height=max(2,height-roof_height)
    floors = min(60, max(1, int(explicit_floors or round(height / 3.8))))
    floors = min(floors, max(1, int(height / 1.8)))
    mat = tags.get("building:material", tags.get("material", "brick")).lower()
    material = {"brick": "Brick", "concrete": "Concrete", "glass": "Glass", "stone": "Sandstone", "metal": "Metal", "wood": "WoodPlanks"}.get(mat, "Brick")
    palette = {"Brick": "#b68162", "Concrete": "#d6cdb8", "Glass": "#7fa4b0", "Sandstone": "#dccaaa", "Metal": "#858e95", "WoodPlanks": "#92785c"}
    color = tags.get("building:colour", palette[material])
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = {"red": "#a8624d", "brown": "#9c725b", "white": "#e4dfd2", "grey": "#acb0af", "gray": "#acb0af", "beige": "#d6c9ad"}.get(color.lower(), palette[material])
    poly = max(polygons(feature.geometry), key=lambda p: p.area)
    coords = list(poly.simplify(.35,preserve_topology=True).exterior.coords)
    edge = max(range(len(coords) - 1), key=lambda i: math.dist(coords[i], coords[i + 1]))
    roof_color = tags.get("roof:colour", "#737d80")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", roof_color):
        roof_color = "#737d80"
    return Architecture(building_id=feature.id, name=feature.name, height=height, floors=floors,
        min_height=min(max(0, number(tags.get("min_height"))), height - 1), roof=roof,
        roof_height=roof_height, roof_color=roof_color,
        facades=[Facade(material=material, color=color, window_style="curtain" if material == "Glass" else "punched")],
        entrances=[Entrance(edge=edge)], signage=tags.get("short_name", tags.get("name", ""))[:100],
        source=("external-gis" if feature.id.startswith("external/") else "osm") if any(t in tags for t in ("height", "building:levels", "building:material", "roof:shape")) else "fallback",
        confidence=.55 if explicit_floors else .25,
        evidence=["https://www.openstreetmap.org/" + feature.id] if not feature.id.startswith("external/") else
                 [tags["source_url"]] if isinstance(tags.get("source_url"),str) and tags["source_url"].startswith("https://") else [])


class VisionAnalyzer:
    """Responses API: images -> compact validated parameters, never instance code."""
    def __init__(self, model: str, cache_dir: Path):
        self.model, self.cache_dir = model, cache_dir
        self.key = os.getenv("OPENAI_API_KEY", "")
        self.failure = None
        cache_dir.mkdir(parents=True, exist_ok=True)

    def analyze(self, feature, baseline: Architecture, refs) -> Architecture:
        if not self.key or not refs or self.failure:
            return baseline
        content = [{"type": "input_text", "text": (
            "Infer a stylized but recognizable exterior building specification from the provided licensed reference photos. "
            "Identify whether each photo actually depicts the named building; ignore unrelated pictures. Preserve identity and surveyed footprint; "
            "do not generate code. Return ONLY a JSON object matching this Pydantic JSON schema. "
            "Facade edge -1 means all unspecified edges. Exterior vertices are listed clockwise/counterclockwise in local east/south metres; "
            "edge-specific descriptions refer to those vertex indices. Use all-side facades if viewpoint direction is unknown. "
            "Materials/colors, floor count, window rhythm, roofs and distinctive tower/spire/arcade forms matter most. "
            "Features x/z are normalized bounding-box positions. Do not invent clocks or towers. "
            "An isolated image cannot reliably establish hidden facades. Be conservative. 'height' is wall/eave height in metres; roof_height is additional. "
            "Do not change building_id or name. Respect explicit OSM floor counts/heights unless clear evidence contradicts them. "
            "Set source='vision', confidence appropriately, and evidence to the provided reference page URLs. "
            + json.dumps({"schema": Architecture.model_json_schema(), "baseline": baseline.model_dump(), "tags": feature.tags,
                "footprint": list(max(polygons(feature.geometry), key=lambda p:p.area).simplify(.35,preserve_topology=True).exterior.coords),
                "references": [r.model_dump(exclude={"local_path"}) for r in refs]})
        )}]
        for ref in refs:
            b64 = base64.b64encode(Path(ref.local_path).read_bytes()).decode()
            content.append({"type": "input_image", "image_url": "data:image/jpeg;base64," + b64, "detail": "high"})
        body = {"model": self.model, "input": [{"role": "user", "content": content}], "text": {"format": {"type": "json_object"}}, "max_output_tokens": 5000}
        cache_key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        path = self.cache_dir / (cache_key + ".json")
        if path.exists():
            return Architecture.model_validate_json(path.read_text(encoding="utf-8"))
        # Deliberately no automatic retries of paid inference requests.
        req = urllib.request.Request("https://api.openai.com/v1/responses", data=json.dumps(body).encode(),
                                     headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                data = json.load(response)
            text = "".join(c.get("text", "") for o in data.get("output", []) for c in o.get("content", []) if c.get("type") == "output_text")
            spec = Architecture.model_validate_json(text)
            if spec.building_id != baseline.building_id or spec.name != baseline.name:
                raise ValueError("Vision output changed building identity")
            spec.source = "vision"
            spec.evidence = [r.page_url for r in refs]
            path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
            return spec
        except (OSError, ValueError, urllib.error.URLError) as exc:
            # Never include response bodies or authorization headers in logs.
            status = getattr(exc, "code", None)
            if status in (401, 403, 429):
                self.failure = f"HTTP {status}: API unavailable; remaining buildings use fallback"
            log.warning("vision_fallback", extra={"building_id": feature.id, "detail": f"{type(exc).__name__} HTTP {status}"})
            return baseline
