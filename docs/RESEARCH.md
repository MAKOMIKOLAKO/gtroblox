# Infrastructure research and reuse decisions

Research was performed before implementation on 2026-12-01 local time (the first
downloads have 2026-11-30 UTC timestamps). Repository API metadata, complete file
trees, licenses, READMEs and selected implementations were downloaded and inspected.
The small [research metadata records](../research/) preserve the exact source revisions.
Downloaded source snapshots are ignored by Git; they are research material rather
than vendored runtime dependencies.

| Component / inspected revision | License | Implementation findings | Decision and limitations |
|---|---|---|---|
| [WorldLoader](https://github.com/Klingaac/WorldLoader-Roblox-Plugin/tree/87a34b0ad9f5d4d66e093cdc0e04ff189bf0db78) | MIT, copyright Klingaac 2025 | Studio plugin/UI with editable OSM tag rules; HTTP ingestion; latitude-adjusted Web Mercator; interpolated elevation triangles; polygon triangulation and two-wedge triangle construction. Inspected `Main.lua`, `Coordinates`, `GetData`, `GenerateWorld`, `Elevation`, `Triangle`, `PolygonTriangulation`, and `WayProperties`. | Adapt its small triangle-frame construction, retaining the full MIT notice. Do not take its plugin/UI/telemetry code. It needs Studio and does not supply this project's university-name/imagery/spec pipeline. Its polygon triangulator is replaced by GEOS constrained triangulation so courtyard handling is explicit and tested. |
| [Arnis Roblox](https://github.com/adpena/arnis-roblox/tree/ff7984f990336da1d9f303d54b3f2e223bfdab35) | Apache-2.0 | Rust compilation into a versioned JSON manifest and chunked Luau importers. `BuildingBuilder.lua` accumulates material/color mesh batches with 18,000-triangle flush limits, buffer/base64 decoding and EditableMesh fallbacks; `TerrainBuilder.lua` and courtyard/facade tests expose useful scene correctness contracts. Rust `arbx_pipeline/lib.rs` defines typed building/road/water/prop records; `overpass_client.rs` uses cached bbox queries via curl; `overture.rs` normalizes optional exported Overture GeoJSON. | Best candidate for a future high-performance backend. Do not fork its entire runtime for the initial Python vertical slice: it brings Rust, a much larger schema/runtime and optional VertigoSync/imagery integration. Native parts and direct XML avoid mesh upload/capability requirements. No Arnis Roblox code is copied. Its advertised satellite providers still require separate imagery rights review. |
| [Arnis](https://github.com/louis-e/arnis/tree/996368a5a9e82113e81799a536bfd84764e6a86a) | Apache-2.0 | Rust terrain/OSM processing targeting Minecraft and other voxel worlds. Inspected `Cargo.toml`, building-source/construction modules and facade choose/manifest/fit modules. The facade fitter addresses real physical dimensions, bottom-anchored floor bands and repetition rather than arbitrary photo stretching. | Reuse the design principle that architectural parameters/physical dimensions precede geometry. Its voxel output and large multi-game toolchain are unsuitable as this slice's Roblox exporter. No code/assets copied. |
| [OSMnx](https://github.com/gboeing/osmnx/tree/af346c03401c3f6960ae84617061fa5108533183) | MIT | Mature OSM feature/network acquisition with Overpass/Nominatim helpers, cached HTTP, tag/network filters and projection support. Inspected package dependency metadata and `_http`, `_nominatim`, `_overpass`, `_osm_xml`, `_osm_pbf`. | Valuable for future pedestrian graph routing. Importing the whole GeoPandas/NetworkX/Pandas stack is unnecessary to acquire footprints and build parts. Depend directly on Shapely and pyproj; implement the small required query/cache adapter. |
| [Roblox Studio MCP](https://create.roblox.com/docs/studio/mcp) | Platform interface, not a vendored open-source library | Official stdio JSON-RPC server; skills/tool discovery; multi-Studio IDs; `execute_luau`, screenshot, play controls and script tools. Tool schemas and the current Roblox documentation/permissions skills were inspected. Studio exposes permission-gated operations, not unrestricted filesystem/engine access. | Implement a small stdio client with no MCP SDK dependency, bounded geometry batches and actual image capture. A Studio connection is optional. No publishing or asset uploads are required. Private local asset loading was unavailable, so the preview uses the ordinary permitted native-instance importer. |
| [Rojo](https://github.com/rojo-rbx/rojo/tree/84e098e7522752d6ded3be11d6caf4dd255d51b8), [docs](https://rojo.space/docs/v7/) | MPL-2.0 | Rust filesystem-to-DataModel build/sync tool. Inspected project/build code and project examples; supports native model paths and script mapping. Downloaded the official Windows v7.7.1 release for actual build validation. | Export a standard optional project. Generate XML directly so Rojo is not mandatory. Use Rojo's binary writer/type checks to validate and provide a compact `.rbxl` demonstration. No tool binaries or Rojo source are committed. |

## Geographic and reference providers

**OpenStreetMap/Nominatim/Overpass.** ODbL geographic data with attribution. It is
well suited to name resolution, boundaries, paths and building semantics. Public
endpoints have capacity/rate limits and variable completeness. The implementation
uses bounded queries, an identifiable User-Agent, caching, host spacing, Retry-After
handling and endpoint fallback. It never invents a building footprint after a failed
download. Height/floor defaults are marked as inference/fallback.

**Overture Maps.** The [Buildings documentation](https://docs.overturemaps.org/guides/buildings/)
and [DuckDB access guide](https://docs.overturemaps.org/getting-data/duckdb/) were
fetched. Its GeoParquet releases and GERS/source lineage are useful for gap filling,
height enrichment and stable IDs. Release/source-specific license obligations must
be retained; do not assume a single license erases OSM-derived obligations. A local
WGS84 GeoJSON adapter normalizes building names, floors, heights, facade and roof
fields with explicit attribution and overlap precedence. Automatic multi-gigabyte
release download/query infrastructure is intentionally outside this slice; DuckDB
is not added as a mandatory dependency.

**USGS.** The [EPQS documentation](https://epqs.nationalmap.gov/v1/docs) was fetched.
EPQS provides US elevation queries and is implemented as an optional capped-grid
provider. Public Terrarium tiles provide the default global elevation path and were
actually retrieved for Georgia Tech. Terrain source and availability are reported;
missing coverage falls back to flat rather than fabricated topography.

**University GIS.** The [Georgia Tech campus map](https://map.gatech.edu/) was
inspected. Its public front end uses Concept3D assets, which does not itself grant
reuse permission for imagery or 3D assets. No such assets were extracted. The live
OSM building records include historical Georgia Tech GIS source attribution and
building identifiers, and those source strings are preserved. Universities can
provide better footprint/height datasets, but schemas, permissions and licenses vary;
the explicit licensed GeoJSON adapter is a practical, institution-independent boundary.

**Wikidata and Wikimedia Commons.** Wikidata P18 identifies building image filenames;
Commons supplies file description, image URL, author and license metadata. Actual
requests returned usable exterior photos for the major Georgia Tech landmarks.
Reference selection rejects obvious unrelated images and only downloads supported
free licenses. A name match can still identify an obsolete building or dated view.
The student-center search exposed both unrelated person photography and an old
1972 campus image: the former is now filtered, and the latter is not used to claim
a current architectural reconstruction.

**Multimodal inference.** [Official OpenAI image-input documentation](https://developers.openai.com/api/docs/guides/images-vision)
was fetched before implementing Responses API image analysis. The integration sends
image inputs and a strict parameter contract, validates JSON independently, caches
successful results and bounds its budget. During actual development the configured
key returned HTTP 401. That unsuccessful inference is recorded; reviewed example
parameters and metadata fallback are used instead. Successful live inference is an
outstanding integration validation requirement with valid credentials.

## Selected architecture

The reusable components with the highest benefit and lowest coupling are GEOS,
PROJ, the small MIT wedge-frame algorithm, native Roblox XML, and optional Rojo/MCP
interfaces. More extensive Arnis mesh batching and OSMnx routing remain credible
extensions when primitive count or navigation warrants their larger dependencies.

Generated geometry is an explicit reproducible artifact. Acquisition, inference,
geometry, export and rendering have separate evidence/status records. A renderer
failure cannot be hidden behind a successful XML parse, and a screenshot cannot be
misreported as quantitative reference-image acceptance.
