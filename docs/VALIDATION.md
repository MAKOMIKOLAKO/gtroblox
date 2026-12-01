# Actual validation results

Executed on Windows with Python 3.13.9, Shapely 2.1.2, pyproj 3.7.2, Pydantic 2.12.4,
Pillow 12.0.0, pytest 8.4.2 and the official Rojo 7.7.1 Windows binary.
Work took place on 2026-12-01 local time; logs use UTC.

## Delivered Georgia Tech demonstration

| Measurement | Actual result |
|---|---|
| Focus | Mapped Tech Green feature, selected by name; no coordinate constant |
| Origin | 33.77466235077328, -84.39732909908476; derived from the feature geometry |
| Crop | 650 m half-width, 1.3 km square |
| Geographic features | 2,882 |
| Building/component records | 291; this count includes mapped building parts |
| Anchored BaseParts | 59,558 |
| Elevation | Real Terrarium grid, complete; offset datum 268.50893923571886 m |
| Architecture | 60 OSM-enriched, 225 fallback, 6 reviewed-reference specifications |
| Licensed reference photos | 14 in the final reference manifest |
| Native binary place | `output/georgia-tech/campus.rbxl`, approximately 1.66 MiB |
| XML place/model | Approximately 49.59 MiB each |
| Scene SHA-256 | `cf73eab02233d66cc2a63a2e0cf6886e6c8308452c86eae432aaea4e09f31f5e` |

The geographic snapshot, elevation grid, architecture files, attribution and full
scene manifest are included alongside the place. [Generation report](../output/georgia-tech/report.json).

## Executed checks

**Python tests:** 26 passed, 5.98 seconds in the recorded final run.
[JUnit result](../output/georgia-tech/validation/pytest.xml). The suite covers
coordinate orientation/round trips; concave/hole-preserving triangulation; fragmented
relations and duplicate member suppression; wedge area/frames; five roof forms;
determinism; spawn and XML exports; flat/sloping terrain upper surfaces and path
clearance; offline caching; licenses; schema/vision failures; Overture fields;
transport packing; explicit roof-inclusive height conversion; and two actual
renderer/evaluator subprocess iterations.

**Compilation:** `python -m compileall -q campus generate.py render.py playtest.py
verify.py tools/studio_batches.py` completed successfully.

**Packaging:** `pip wheel --no-deps --no-build-isolation .` succeeded. The resulting
wheel was inspected and includes both Luau runtime/importer templates.

**Roblox format validation:** Rojo successfully read the exported model/project and
built the delivered binary place. Its binary type validation caught an incorrect
floating-point SpawnLocation.Duration during development; the exporter now emits
the required integer. The final build includes lighting, atmosphere, guide script
and StarterPlayer settings. XML place generation remains independent of Rojo.

**Geographic footprint measurement:** Actual exported BuildingMass wedge plan areas
were compared with all 291 mapped outlines, subtracting explicitly mapped building
parts before comparison. Median relative area error was **0.0032%**, the 95th
percentile was **0.4103%**, and the maximum was **2.5260%**. The difference is from
0.35 m topology-preserving simplification. This validates plan area fidelity, not
photographic similarity. [Measured data](../output/georgia-tech/validation/geometric-metrics.json).

**Offline repeatability:** A separate full regeneration from the delivered geographic,
elevation and architecture snapshots completed with zero downloads and zero HTTP
cache accesses. It generated 59,558 parts and the **identical scene SHA-256** above.
The replay took 129.38 seconds while other validation work was running. The ordinary
final demonstration generation took 101.66 seconds. Timings are observations, not
performance guarantees.

**Name-only execution:** The exact command `python generate.py --campus "Georgia
Institute of Technology"` completed without a snapshot, focus override, reviewed
specification directory, or vision model. It automatically chose the same Tech Green
origin and generated a separate 600 m half-width crop with **262 building/component
records, 53,074 parts**, real elevation, and 16 references. Its runtime was 191.74
seconds with 25 downloads and 26 cache hits.
[Run report](../output/georgia-institute-of-technology/report.json). This automatic
run uses metadata/fallback architecture; it does not inherit the reviewed demo's
landmark appearance.

**Different university:** `python generate.py --campus "Massachusetts Institute of
Technology, Cambridge" --radius 200 --imagery-limit 0 --elevation none --detail low`
completed from live name/OSM lookup without source edits: **131 building/component
records and 26,878 parts**, with explicitly flat terrain. Runtime was 57.9 seconds.
[Run report](../output/mit/report.json). This run preceded the later global decoration
budget reduction, so a fresh run with current code may have fewer decorative parts.
It was format-checked through Rojo XML serialization; it was not visually inspected
or playtested in Studio.

## Actual Studio rendering and visual loop

A connected Studio session received the **entire 59,558-part scene** through the
public MCP `execute_luau` tool in batches of at most 1,000 parts. The preview lives
in a tagged model; unrelated existing Studio objects were retained. No asset was
uploaded and no experience was published or saved to the user's existing cloud place.

The final renderer saved **14 viewpoints**: two each for Clough, Evans Administration,
Tech Tower, Price Gilbert, Crosland, Klaus, and the student center.
[Render report](../output/georgia-tech/validation/render-report.json). The rendered
native primitives are the same scene data exported to the place; the exact binary
file and its client guide were not separately opened and playtested through MCP.

The agent inspected downloaded licensed reference images and actual Studio captures.
The bounded revision sequence was:

1. Render the initial metadata fallback. Clough had generic brick/window rows;
   Tech Tower's mapped component was shorter than its parent and lacked the spire.
   [Baseline Clough](../output/georgia-tech/validation/baseline-clough.jpg) and
   [baseline tower](../output/georgia-tech/validation/baseline-tower.jpg).
2. Update six ordinary schema files from the inspected references, regenerate, and
   inspect the next Studio views. Add Clough glazing/shades/roof garden, a tall
   Tech Tower component and steep roof, Crosland vertical glazing/fins, and Klaus's
   upper ribbon facade/overhang. Preserve surveyed footprints.
3. Inspection showed terrain-shell thickness covering road/path surfaces. Seat the
   terrain beneath its DEM plane, add flat/sloping regression checks, regenerate
   and render all 14 views again. Paths and road networks are visible in final views.

Examples of final evidence:

![Clough and the libraries](../output/georgia-tech/validation/relation_3178622-view-0.jpg)

![Tech Tower](../output/georgia-tech/validation/way_28951319-view-0.jpg)

![Klaus curved facade](../output/georgia-tech/validation/way_42706123-view-1.jpg)

These are actual Studio screenshots. Qualitative inspection found the principal
revised features present. It also found approximation: simplified slate roof forms,
too much glazing on some library faces, plain generic secondary buildings and
incomplete current student-center detail. No aligned-reference silhouette IoU or
calibrated facade-color acceptance was established. The result is **rendered and
inspected, not quantitatively accepted**.

## Actual Studio playtest

The smoke-test script started Play, found the generated spawn, placed a normal
Roblox character there, queried the generated ground, issued Humanoid movement,
requested a jump, captured the result and stopped Play. It ran against the full
MCP preview in the connected existing place.

| Check | Criterion | Measured result |
|---|---|---|
| Ground | Generated ground hit required | `CampusSpawn` hit |
| Walking | At least 12 studs | **21.17097 studs** |
| Jump rise | At least 2 studs | **7.25928 studs** |
| Vertical drift while walking | Less than 10 studs | **-1.84080 studs** |
| Character health | Greater than zero | **100** before/after |

**Passed.** [Machine-readable result](../output/georgia-tech/validation/playtest/playtest.json).

![Actual character test](../output/georgia-tech/validation/playtest/character.jpg)

This verifies outdoor collision and basic movement/jumping. It does not establish
sustained FPS, mobile device performance, navigation to every landmark, accessibility
of every ramp, or the behavior of interiors/doors. The exported guide/sprint script
was not separately exercised by this smoke test.

## Remaining limitations

- The available multimodal key returned **HTTP 401**. Failure fallback was exercised;
  successful live multimodal inference remains unvalidated with real credentials.
  Six reviewed landmark specifications were created from inspected licensed images.
  Their source labels and evidence links make that intervention explicit.
- Full unattended, recognizable architecture for arbitrary universities is not a
  proven outcome. The name-only pipeline works; visual fidelity depends on open
  data, suitable images and valid inference/evaluation configuration.
- Current Commons coverage for the John Lewis Student Center was insufficient;
  an old student-center image is retained as attributed reference, while geometry
  uses current mapped footprint and three-storey metadata. Price Gilbert references
  show renovation, so facade confidence is lower. Photos are not complete surveys.
- Heights often rely on floor-count/default inference. DEM sampling is coarse,
  foundations are simplified, and some small facade/roof details are omitted.
- Roofs approximate complex concave structures; decorative windows and doors sit
  on solid building masses. There are no walkable interiors or functional doorways.
- Primitive geometry uses more instances than optimized merged meshes. Streaming,
  bounded decoration and static anchoring are implemented; sustained CPU/GPU/FPS
  and low-memory-device profiling has not been performed.
- The explicit crop is a focused campus environment, not a promise of the entire
  university property system. Adjacent public buildings/roads can appear. Multi-site
  campuses, ambiguous names, incomplete OSM coverage and polar/dateline cases need care.
- Overture/university GIS enrichment is a licensed GeoJSON adapter, not an automatic
  institution-specific web crawler or release download service. Public API capacity
  and data/image licenses remain external constraints.
- Quantitative visual acceptance requires camera-aligned masks/facade patches from
  an evaluation adapter. The bounded orchestration and actual Studio renderer work;
  no fabricated similarity score is substituted for missing evidence.
