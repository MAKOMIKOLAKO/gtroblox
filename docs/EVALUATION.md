# Rendering, feedback and acceptance

Generation, rendering, inspection and acceptance are distinct states. The generation
report starts as `unverified`. `render.py` uses a connected Studio MCP server to create
the generated native scene and save two actual viewpoints per selected building.
Its report remains `rendered`, with `inspected: false`, until somebody or an evaluator
actually examines the evidence. `playtest.py` separately measures character motion,+jump rise and a ground collision hit in a running Studio play session.

The delivered [validation report](VALIDATION.md) records the actual execution.
Baseline and revised screenshots demonstrate a bounded agent-guided visual loop.
The photographs were inspected and architectural parameters revised as JSON inputs.
No quantitative likeness acceptance was established: the reference photographs are
not camera-aligned segmented building masks.

## Automated bounded feedback interface

`campus.evaluation.feedback_loop` and `verify.py` implement the executable adapter
contract. They regenerate only the affected building, invoke a renderer and evaluator,
validate returned observations/specifications, preserve building identity, and stop
after 1–5 iterations (default 2). They accept argv arrays rather than executing shell
strings. Commands receive one appended absolute request JSON path.

```powershell
python verify.py --project output/my-campus --building-id way/123 --render-command-json '["python","my_renderer.py"]' --evaluate-command-json '["python","my_evaluator.py"]' --max-iterations 2
```

On Windows, passing JSON argument arrays can be more convenient through a Python
caller because shell quoting rules vary. Both adapters are ordinary external
executables and can be implemented around Studio MCP or another licensed renderer.

A renderer request includes:

```json
{
  "scene_path": "absolute/path/scene.json",
  "references_path": "absolute/path/references.json",
  "spec": {"building_id": "way/123", "name": "Hall", "height": 12, "floors": 3},
  "iteration": 0,
  "response_path": "absolute/path/iteration-0.render.json"
}
```

The complete spec includes the remaining default/schema fields. The renderer writes:

```json
{"images": ["absolute/path/front.png", "absolute/path/back.png"]}
```

Both image files must exist. The evaluator receives the spec, iteration,
`rendered_images`, scene/reference paths, and its own `response_path`. It writes:

```json
{
  "observation": {
    "building_id": "way/123",
    "iteration": 0,
    "rendered_images": ["absolute/path/front.png", "absolute/path/back.png"],
    "reference_images": ["absolute/path/reference.jpg"],
    "silhouette_iou": 0.65,
    "facade_color_error": 0.28,
    "status": "inspected",
    "notes": ["The upper facade needs a wider glazed band."]
  },
  "proposed_spec": {"building_id": "way/123", "name": "Hall", "height": 12, "floors": 3}
}
```

`proposed_spec` is optional and must be a valid complete architectural specification;
defaults are filled by the schema. The next iteration regenerates geometry with it.
`history.json` records every actual observation. Missing files, wrong identities,
changed image lists, invalid numbers or malformed schemas fail validation.

Acceptance requires actual rendered/reference files plus both of these gates:

- Building silhouette IoU ≥ 0.72, from **camera-aligned binary masks**.
- Normalized mean RGB facade color error ≤ 0.20, from deliberately cropped facade patches.

`compare_masks` calculates real mask intersection-over-union; `compare_facade_colors`
calculates the patch color statistic. Neither pretends that arbitrary photograph
pixels or an LLM's impression constitute an aligned measurement. Segmentation,
camera calibration, reference dates and evaluator provenance are adapter responsibilities.
Without those measurements, a run may be rendered/inspected but cannot be accepted.

The adapter loop itself is exercised by an executed two-iteration fixture test with
real image files, a renderer subprocess, evaluator subprocess, rejected metrics,
spec revision and regeneration callbacks. That test validates orchestration only;
its fixture metrics are not a claim about the real Georgia Tech scene.

## Current gaps

There is no universal automatic facade segmentation/camera-calibration service in
this version. A valid multimodal API can infer architectural parameters, while a
custom evaluation adapter can refine them using paired renders. The included real
Studio renderer and the bounded orchestration are working; fully unattended,
quantitatively accepted reconstruction across arbitrary campuses remains unproven.
