"""Bounded visual feedback contract and image-based measurements.

Render/evaluator adapters are explicit external commands so this works with a local
Studio bridge or another renderer without tying generation to one MCP client.
"""
from __future__ import annotations
import json
from pathlib import Path
import subprocess
from PIL import Image
from .schema import Architecture, Observation


def compare_masks(rendered: Path, reference: Path):
    """Measured IoU of aligned binary building masks (white foreground).

    A raw photograph is NOT an acceptable mask. Segmentation and camera alignment
    must be supplied by the evaluation adapter; never compare arbitrary photo pixels.
    """
    a=Image.open(rendered).convert("L")
    b=Image.open(reference).convert("L")
    if a.size!=b.size:raise ValueError("Masks must have equal size and camera alignment")
    pairs=list(zip(a.getdata(),b.getdata()))
    intersection=sum(x>127 and y>127 for x,y in pairs)
    union=sum(x>127 or y>127 for x,y in pairs)
    return intersection/union if union else 0.0


def compare_facade_colors(rendered: Path, reference: Path):
    """Normalized RGB mean distance of explicitly cropped, facade-only patches."""
    import math
    from PIL import ImageStat
    a=ImageStat.Stat(Image.open(rendered).convert("RGB")).mean
    b=ImageStat.Stat(Image.open(reference).convert("RGB")).mean
    return math.dist(a,b)/(255*math.sqrt(3))


def feedback_loop(spec: Architecture, directory: Path, render_command: list[str], evaluate_command: list[str],
                  regenerate, max_iterations=2, min_iou=.72, max_color_error=.20, context=None):
    """Commands consume one request JSON path and write response JSON to its path.

    Renderer response: {images:[paths]}; evaluator response: {observation:{...},
    proposed_spec:{...}}. Paths must exist. Only measured, evidence-backed acceptance.
    """
    if not 1<=max_iterations<=5:raise ValueError("max_iterations must be 1..5")
    directory.mkdir(parents=True,exist_ok=True)
    history=[]
    for iteration in range(max_iterations):
        regenerate(spec)
        stem=directory/f"iteration-{iteration}"
        render_result=stem.with_suffix(".render.json")
        request=stem.with_suffix(".request.json")
        request.write_text(json.dumps({**(context or {}),"spec":spec.model_dump(),"iteration":iteration,"response_path":str(render_result.resolve())}),encoding="utf-8")
        subprocess.run([*render_command,str(request.resolve())],check=True,timeout=240)
        rendered=json.loads(render_result.read_text(encoding="utf-8"))
        images=rendered.get("images",[])
        if len(images)<2 or any(not Path(p).is_file() for p in images):
            raise ValueError("Renderer must produce at least two existing viewpoint images")
        result=stem.with_suffix(".evaluation.json")
        request.write_text(json.dumps({**(context or {}),"spec":spec.model_dump(),"iteration":iteration,"rendered_images":images,
                                      "response_path":str(result.resolve())}),encoding="utf-8")
        subprocess.run([*evaluate_command,str(request.resolve())],check=True,timeout=240)
        response=json.loads(result.read_text(encoding="utf-8"))
        observation=Observation.model_validate(response["observation"])
        if observation.building_id!=spec.building_id or observation.iteration!=iteration:
            raise ValueError("Evaluator response identity/iteration mismatch")
        if observation.rendered_images!=images or any(not Path(p).is_file() for p in observation.reference_images):
            raise ValueError("Evaluator returned missing or different evidence")
        accepted=(bool(observation.reference_images) and observation.silhouette_iou is not None and
                  observation.silhouette_iou>=min_iou and observation.facade_color_error is not None and
                  observation.facade_color_error<=max_color_error)
        observation.status="accepted" if accepted else "rejected"
        history.append(observation.model_dump())
        (directory/"history.json").write_text(json.dumps(history,indent=2),encoding="utf-8")
        if accepted:return spec,history
        if "proposed_spec" in response and iteration+1<max_iterations:
            revised=Architecture.model_validate(response["proposed_spec"])
            if revised.building_id!=spec.building_id or revised.name!=spec.name:
                raise ValueError("Evaluation changed building identity")
            spec=revised
    return spec,history
