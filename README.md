# Campus-to-Roblox

Generate a geographically grounded Roblox campus from a university name. Python resolves
the campus, downloads and caches public geographic data, builds deterministic native
Roblox geometry, and writes a place that opens without a plugin or runtime download.

The included Georgia Tech demonstration contains 291 building/part records across a
1.3 km square around Tech Green. It includes licensed-image-informed specifications
for Clough, Tech Tower/Evans, the two libraries, and Klaus. The John Lewis Student
Center uses its mapped footprint and storey count. These specifications are optional
input data; the generator contains no Georgia Tech building IDs or coordinates.

![Actual Roblox Studio render](output/georgia-tech/validation/relation_3178622-view-0.jpg)

This is a functional first version. Automatic geographic generation works for new
university names; automatic architectural fidelity depends on imagery and a working
vision API. The API key available during development returned HTTP 401. The shipped
demonstration therefore uses six explicitly marked, reviewed reference specifications.
See [actual validation and limitations](docs/VALIDATION.md), and the
[upstream research](docs/RESEARCH.md).

## Install

Use Python 3.11 or newer. From the repository root:

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe generate.py --campus "Georgia Institute of Technology"
```

On macOS/Linux use `.venv/bin/python` instead. An already prepared Python environment
can run `python generate.py ...` directly. The entry point also recognizes a local
`.vendor` directory; this checkout's development dependencies were installed there.

The name-only command writes to `output/georgia-institute-of-technology/`. A new campus
needs no source changes:

```powershell
python generate.py --campus "Massachusetts Institute of Technology, Cambridge" --radius 200 --imagery-limit 0 --elevation none
```

Include a city/country when the name is ambiguous. The default generation half-width
is 600 metres. A larger `--radius` expands the scene; `--detail low` reduces decorative
instances, and `--max-parts` provides an explicit budget. Large areas can exceed that
budget and produce a clear error instead of a silently incomplete place.

## Open the delivered demonstration

Open [campus.rbxl](output/georgia-tech/campus.rbxl) in Roblox Studio and press Play.
WASD moves, Space jumps, and Shift runs. The place includes an outdoor spawn,
anchored collision geometry, spatial streaming, daylight, atmosphere, and a campus
guide with the required OSM credit. Entrances are decorative; building interiors
are not modeled.

The generated directory contains the following files. Git includes the native
`campus.rbxl` demo, snapshots, parameters, and validation evidence; large XML exports
(`campus.rbxlx` and `campus.rbxmx`) are kept locally and excluded from Git. Run the
offline reproduction command below to regenerate them before using the Rojo project.

| File | Purpose |
|---|---|
| `campus.rbxlx` | Complete text Roblox place; generation does not require Rojo |
| `campus.rbxmx` | Native model for insertion into an existing Studio project |
| `default.project.json` | Optional Rojo project for filesystem workflows |
| `scene.json` | Renderer-independent primitive manifest, in metres |
| `source.json`, `elevation.json` | Portable geographic/elevation snapshots |
| `architecture/`, `architecture.schema.json` | Validated building parameters and schema |
| `features.geojson` | **Local east/south metre coordinates**, explicitly declared in the file |
| `map.svg` | Geographic map preview; this is not a 3D render |
| `references/`, `references.json`, `attribution.json` | Reference photos, authors, licenses and provenance |
| `report.json`, `generation.log`, `validation/` | Counts, fingerprints, logs and actual Studio evidence |

Use File → Open for a place; for the model, use Studio's Insert from File workflow.
An optional Rojo 7.7.1 build was executed successfully during development:

```powershell
rojo build output/georgia-tech/default.project.json --output output/georgia-tech/campus.rbxl
```

Rojo is not needed for ordinary generation or opening the generated XML place.
Neither generation nor rendering publishes an experience to Roblox.

## Reproduce the reviewed Georgia Tech scene offline

The delivered snapshots and parameter files remove the need for geographic or AI
network requests. From the repository root:

```powershell
python generate.py --campus "Georgia Institute of Technology" --focus "Tech Green" --radius 650 --snapshot output/georgia-tech/source.json --elevation-snapshot output/georgia-tech/elevation.json --spec-dir examples/georgia-tech/architecture --imagery-limit 0 --offline --output output/reproduced
```

Keep `--seed 42` (the default), the same radius, origin, and dependency versions for
the same scene fingerprint. A new output folder avoids replacing the delivered
reference manifest and validation evidence. `--focus` names an acquired geographic
feature; it never injects coordinates. Without it, the generator selects a sizeable
central lawn/quad using generic geometry and tags.

## Optional vision analysis

Vision is explicitly opt-in. Set `OPENAI_API_KEY` and either pass `--vision-model` or
set `CAMPUS_VISION_MODEL`. For example, in PowerShell:

```powershell
$env:OPENAI_API_KEY = "your-key"
python generate.py --campus "Your University, City" --vision-model gpt-4.1 --imagery-limit 8
```

The model receives at most two licensed reference photos per selected building and
returns a compact architecture JSON object. Pydantic validates it before deterministic
geometry generation. Footprints remain authoritative geographic data. Responses are
cached by model, images and prompt. Failed requests are not retried automatically;
401/403/429 stops further inference in that run. Missing images, missing credentials,
or invalid inference falls back to OSM metadata and conservative defaults.

`--priority "Building alias"` can be repeated to allocate the imagery budget to
particular evaluation targets. It affects selection only. `--spec-dir` can load
reviewed or previously inferred parameters for any campus, keyed by source ID.
The configuration examples in [.env.example](.env.example) are illustrative;
environment files are not loaded automatically.

Imagery retrieval uses Wikidata P18 and Commons file/search metadata, filters for
CC BY/CC BY-SA/CC0/public-domain licenses, records attribution, and rejects obvious
interiors/portraits and title mismatches. Search identity and image dates still need
review. Photos are not mapped onto facades or uploaded as Roblox assets.

## Elevation, external GIS and caching

Terrarium public elevation tiles are the default global provider. USGS EPQS is
available with `--elevation usgs`; its grid is capped to control public API requests.
If an elevation grid is incomplete, the entire grid falls back to flat and reports
that fact. `--elevation none` explicitly requests this fallback.

To supplement OSM with a licensed Overture/university WGS84 GeoJSON export:

```powershell
python generate.py --campus "Your University, City" --extra-geojson campus-buildings.geojson --extra-attribution "Provider; dataset URL; release; license"
```

Overture building names, height, floor count, and facade/roof fields are normalized.
Other university GIS exports should expose OSM-style `building`, `name`, `height`,
and `building:levels` properties. External building outlines replace substantially
overlapping OSM outlines and retain useful OSM names/tags. The explicit geographic
crop limits external data to the selected area. Automatic crawling of individual
university GIS websites is not implemented, since access and reuse terms vary.

HTTP results use content-addressed files in `cache/http`, with URL, date, checksum
and content-type sidecars. Requests are rate limited per host with bounded retries
and Retry-After handling. `--offline` refuses cache misses. Cached snapshots do not
expire automatically: use a new `--cache` directory for deliberately refreshed data.
Set an identifiable `CAMPUS_USER_AGENT` for public endpoint usage.

## Render and inspect through Studio MCP

[Roblox's official Studio MCP guide](https://create.roblox.com/docs/studio/mcp)
describes connecting an installed Studio session. The included stdio client accepts
the usual JSON `mcpServers`/`servers` configuration or TOML `mcp_servers` configuration.
It uses ordinary permission-gated public Studio tools and needs no Python MCP SDK.

```powershell
python render.py --scene output/georgia-tech/scene.json --mcp-config path/to/mcp.json --replace --building-id relation/3178622 --building-id way/28951319
python playtest.py --mcp-config path/to/mcp.json --output output/georgia-tech/validation/playtest
```

Choose `--studio-id` if multiple sessions are connected. Rendering adds a tagged
`CampusToRobloxPreview` model, parents batches of at most 1,000 parts, and captures
two viewpoints per requested building. `--replace` removes only a previously tagged
preview. It does not save or publish the user's existing place. The playtest starts
and stops Play, chooses the campus spawn, and measures actual walking, jumping and
ground collision. It is a smoke test, not device/FPS profiling.

`render-report.json` records **rendered**, not accepted. Capturing a screenshot is
not a similarity measurement. [Evaluation adapter documentation](docs/EVALUATION.md)
explains the bounded render/evaluate/regenerate loop, evidence requirements, and
quantitative acceptance gates. The actual demonstration was visually inspected;
no aligned-reference silhouette IoU was established.

## Development

```powershell
python -m pytest -q
python -m compileall -q campus generate.py render.py playtest.py verify.py
```

The tests cover concave polygons/courtyards, fragmented OSM relations, coordinate
orientation and round trips, wedge area and orthonormal frames, all roof types,
deterministic generation, safe spawn/collision exports, terrain/path alignment,
offline caching, license filtering, schema failures, vision failures, Overture
normalization, packed transport and bounded feedback execution.

Independent components live in [campus/](campus/): ingestion, coordinates, caching,
terrain, imagery, architecture/schema, geometry, Roblox export/runtime, Studio
transport, evaluation and orchestration. See [architecture details](docs/ARCHITECTURE.md).

The source is [MIT licensed](LICENSE). Geographic data and images retain their
own licenses; distribute [third-party notices](THIRD_PARTY_NOTICES.md) and the
generated attribution alongside a shared place. No Google Maps/Earth assets are used.
