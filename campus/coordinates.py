"""Local azimuthal equidistant metres: x east, z south, y up."""
from __future__ import annotations
from dataclasses import dataclass, field
from pyproj import CRS, Transformer
from shapely.ops import transform


@dataclass
class LocalFrame:
    lat: float
    lon: float
    studs_per_m: float = 3.5714285714
    _forward: Transformer = field(init=False, repr=False)
    _inverse: Transformer = field(init=False, repr=False)

    def __post_init__(self):
        if not (-85 <= self.lat <= 85 and -180 <= self.lon <= 180) or self.studs_per_m <= 0:
            raise ValueError("Invalid local frame")
        local = CRS.from_proj4(f"+proj=aeqd +lat_0={self.lat} +lon_0={self.lon} +datum=WGS84 +units=m")
        self._forward = Transformer.from_crs(4326, local, always_xy=True)
        self._inverse = Transformer.from_crs(local, 4326, always_xy=True)

    def project(self, lon: float, lat: float):
        x, north = self._forward.transform(lon, lat)
        return x, -north

    def unproject(self, x: float, z: float):
        return self._inverse.transform(x, -z)

    def geometry(self, geom):
        return transform(self.project, geom)
