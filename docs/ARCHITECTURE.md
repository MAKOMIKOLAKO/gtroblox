# Architecture and generation contracts

The engine uses a small Python core plus native Roblox parts and a short Luau
runtime. GEOS/Shapely and PROJ replace handwritten polygon and map-projection code.
No Blender installation, remote mesh upload, Rust compiler, or Studio connection
is required to produce a place.

```mermaid
flowchart LR
  N[University name] --> G[Nominatim boundary]
  G --> O[Overpass geographic snapshot]
  O --> F[Local projected features]
  E[Terrarium or USGS] --> T[Piecewise planar DEM]
  F --> A[Metadata architecture]
  F --> I[Licensed Commons images]
  I --> V[Optional vision inference]
  V --> S[Validated architecture schema]
  A --> S
  S --> P[Deterministic primitive geometry]
  F --> P
  T --> P
  P --> X[Roblox XML place and model]
  P --> M[Scene manifest]
  M --> R[Optional Studio MCP renderer]
  R --> Q[Evidence and bounded evaluation]
  Q --> S
```

## Geographic acquisition

`ingest.py` resolves a university via Nominatim, prefers educational POIs, preserves
the supplied boundary geometry, and bounds Overpass queries to a campus-sized area.
The queried feature types include buildings/parts, ways, pedestrian links, land use,
trees, parks, pitches, parking, benches and streetlights. Multipolygon members are
assembled with inner holes and consumed member ways are not duplicated.

The generation crop is an explicit square around the focus; it includes adjacent
public access routes rather than strictly discarding everything outside a potentially
incomplete university property relation. Building outlines intersecting the crop are
retained whole. The boundary and source metadata remain available for audit.

External Overture/GIS GeoJSON is an optional WGS84 adapter with explicit attribution.
It normalizes Overture naming/height/floor/roof fields, crops to the requested area,
and removes substantially overlapping primary OSM building outlines (IoU > 0.6).

## Coordinates and elevation

All computation uses a campus-centred WGS84 azimuthal equidistant projection in
metres. Local X is east, local Z is south, local Y is up. This preserves true
campus-scale distances without the latitude scale error of raw Web Mercator.
Export applies one configurable scale, 3.5714285714 studs/metre by default.
The origin, scale, seed, DEM provider, vertical datum offset, and crop are recorded.

Terrarium tile pixels decode as `R*256 + G + B/256 - 32768` metres. Bilinear tile
sampling populates a grid. Each rendered cell uses two triangles; terrain queries
interpolate those same planes, including the same diagonal. The DEM describes the
upper surface, so wedge thickness is seated beneath it. That detail was corrected
after Studio inspection showed roads being covered by the terrain shell.

USGS EPQS is an alternative for US sites. A partial or unavailable grid becomes a
reported flat fallback. DEM resolution is deliberately coarse and is not a survey.
The offset datum is the grid minimum; absolute source elevations remain reconstructable.

## Architectural representation

`schema.py` defines version 1.0 with strict unknown-field rejection, finite numbers,
bounded counts/dimensions, colors, floor/height consistency, per-edge facades,
window rhythm, floor start, columns, fins, sunshades, entrances, roof form/overhang,
signage, normalized distinctive features and evidence/confidence/source labels.

The footprint polygon and its dimensions are authoritative geospatial evidence:
`features.geojson` stores the full local polygon, while `scene.json` building records
include bounds and area. The architecture's building ID binds these dimensions to
height/floor/facade parameters. Vision cannot resize or relocate the footprint.
Facade edge indices address the exterior simplified by 0.35 m with topology preserved.
Missing edges after part subtraction use a valid entrance-edge fallback.

Architectural style is descriptive metadata; explicit facade/roof/feature parameters
drive geometry. A model never emits Roblox instance code. Optional reviewed JSON files
use exactly the same schema and builder as automatic inference. The six example
Georgia Tech files are evidence-backed inputs, not campus-specific control flow.

## Geometry and performance

GEOS constrained Delaunay triangulation preserves concave footprints and courtyards.
Each triangle becomes up to two extruded native WedgeParts; horizontal extrusion
forms building masses without filling a rectangular bounding box. Parent outlines
subtract contained mapped building parts so towers do not leave a duplicate full-height
shell. Terrain foundations and shells use tiled primitives below Roblox size limits.

Flat, gabled, hipped/pyramidal, and skillion roof surfaces are deterministic. Pitched
forms use clipped affine planes over the footprint's oriented rectangle. This is an
approximation for complex roof systems. Facade panels, windows, cornices, columns,
entrance ramps, overhangs, roof gardens, canopy parts, towers and spires are generated
from validated parameters. Doors indicate entrances; solid building masses have no
walkable interiors.

Road/path widths come from tags or type-based defaults and are sampled along mapped
lines. Intersections are overlaps of continuous same-material segments. Tagged separate
sidewalks are preserved; explicit sidewalk tags can generate a broader supporting strip.
Land polygons follow DEM cell planes. Mapped trees and seeded vegetation avoid buffered
building/path obstacles; benches and lights are ordinary anchored parts.

Decoration budgets favour vision/reviewed landmarks, reduce generic/far building windows,
and impose a hard global part limit. All static geometry is anchored. Non-collision
details disable querying/touching and unnecessary shadows. Models are named/grouped and
building/chunk models stream atomically. Spatial streaming is enabled in place/project
exports. This avoids runtime world construction in the exported place, but primitive
counts remain larger than an optimized mesh/texture atlas implementation.

## Export and Studio

`export.py` writes a complete XML place and native model directly; XML escaping handles
names/signs and no asset IDs need uploading. The optional Rojo project packages the same
model, client guide, lighting, atmosphere and StarterPlayer settings. Binary places can
be built with Rojo. Rojo's type checker caught a SpawnLocation property type error
before final delivery, which was corrected to an integer.

`studio.py` implements newline-delimited MCP JSON-RPC over a configured stdio process.
It initializes the connection, discovers tool schemas, lists Roblox skills/studios,
uses permission-gated `execute_luau` with bounded batches, and saves actual screenshot
image payloads. It never uses engine-private local asset loading, HTTP from game code,
uploads, Open Cloud publishing, or persistent credentials. Failed permission-gated
operations cannot be interpreted as a successful render.

`render.py` is the rendering CLI; `playtest.py` records actual client movement/jump/ground
checks. `verify.py` binds the generic bounded feedback loop to one building and rebuilds
only that building's geometry in the scene. External adapters must provide evidence
and measurements to establish acceptance; missing data remains unverified/rejected.
