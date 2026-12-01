"""Versioned architecture schema; all dimensions are metres before export."""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Facade(StrictModel):
    # Index into the exterior footprint edges, or -1 for all unspecified edges.
    edge: int = Field(default=-1, ge=-1)
    material: Literal["Brick", "Concrete", "Sandstone", "Glass", "Metal", "WoodPlanks"] = "Brick"
    color: str = Field(default="#b68162", pattern=r"^#[0-9a-fA-F]{6}$")
    window_spacing: float = Field(default=3.4, ge=1.2, le=12)
    window_width: float = Field(default=1.7, ge=.4, le=10)
    window_height: float = Field(default=1.8, ge=.4, le=6)
    window_style: Literal["punched", "ribbon", "curtain", "none"] = "punched"
    columns: int = Field(default=0, ge=0, le=24)
    sunshade_depth: float = Field(default=0, ge=0, le=3)
    vertical_fins: int = Field(default=0, ge=0, le=40)
    window_floor_start: int = Field(default=0, ge=0, le=60)


class Entrance(StrictModel):
    edge: int = Field(ge=0)
    fraction: float = Field(default=.5, ge=.1, le=.9)
    width: float = Field(default=2.2, ge=1, le=8)
    canopy: bool = True


class DistinctiveFeature(StrictModel):
    kind: Literal["tower", "cupola", "clock", "arcade", "parapet", "spire", "roof_garden"]
    # Normalized local bounding-box position, constrained to footprint by builder.
    x: float = Field(default=.5, ge=0, le=1)
    z: float = Field(default=.5, ge=0, le=1)
    width: float = Field(default=4, ge=1, le=30)
    height: float = Field(default=8, ge=.5, le=60)


class Architecture(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    building_id: str
    name: str
    height: float = Field(ge=2, le=250)
    floors: int = Field(ge=1, le=60)
    min_height: float = Field(default=0, ge=0, le=100)
    roof: Literal["flat", "gabled", "hipped", "pyramidal", "skillion"] = "flat"
    roof_height: float = Field(default=2.5, ge=0, le=30)
    roof_overhang: float = Field(default=0, ge=0, le=4)
    roof_color: str = Field(default="#737d80", pattern=r"^#[0-9a-fA-F]{6}$")
    style: str = "stylized campus"
    facades: list[Facade] = Field(default_factory=lambda: [Facade()], min_length=1, max_length=128)
    entrances: list[Entrance] = Field(default_factory=list, max_length=16)
    features: list[DistinctiveFeature] = Field(default_factory=list, max_length=20)
    signage: str = Field(default="", max_length=100)
    signage_height: float = Field(default=4.15, ge=1, le=200)
    source: Literal["osm", "external-gis", "fallback", "vision", "reviewed-reference"] = "fallback"
    confidence: float = Field(default=.25, ge=0, le=1)
    evidence: list[str] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def dimensions_consistent(self):
        if self.min_height >= self.height:
            raise ValueError("min_height must be below height")
        if self.height / self.floors < 1.8:
            raise ValueError("Implausibly small storey height")
        return self


class Reference(StrictModel):
    title: str
    page_url: str
    image_url: str
    license: str
    license_url: str
    author: str
    local_path: str = ""


class Observation(StrictModel):
    """Renderer/evaluator contract. Missing images can never imply success."""
    building_id: str
    iteration: int = Field(ge=0, le=5)
    rendered_images: list[str] = Field(default_factory=list)
    reference_images: list[str] = Field(default_factory=list)
    silhouette_iou: float | None = Field(default=None, ge=0, le=1)
    facade_color_error: float | None = Field(default=None, ge=0, le=1)
    status: Literal["unverified", "rendered", "inspected", "accepted", "rejected"] = "unverified"
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_evidence(self):
        if self.status != "unverified" and not self.rendered_images:
            raise ValueError("Rendered evidence is required")
        if self.status == "accepted" and (not self.reference_images or self.silhouette_iou is None or self.facade_color_error is None):
            raise ValueError("Acceptance requires reference images and measurements")
        return self
