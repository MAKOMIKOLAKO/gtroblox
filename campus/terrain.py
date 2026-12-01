"""Public Terrarium DEM tiles or USGS EPQS; honest flat fallback."""
from __future__ import annotations
from io import BytesIO
import logging
import math
from PIL import Image
from .cache import AcquisitionError

log = logging.getLogger(__name__)


class Elevation:
    def __init__(self, frame, cache, provider="terrarium"):
        self.frame, self.cache, self.provider = frame, cache, provider
        self.tiles = {}
        self.failures = 0
        self.samples = 0
        self.datum = 0.0
        self.grid = None
        self.radius = 0
        self.available = False

    def raw(self, x, z):
        lon, lat = self.frame.unproject(x, z)
        if self.provider == "none":
            return None
        try:
            if self.provider == "usgs":
                result = self.cache.json("https://epqs.nationalmap.gov/v1/json", {"x": f"{lon:.7f}", "y": f"{lat:.7f}", "units": "Meters", "wkid": 4326, "includeDate": "False"})
                value = float(result["value"])
                return value if value > -1000 else None
            zoom = 14
            n = 2 ** zoom
            u = (lon + 180) / 360 * n * 256
            v = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256
            def pixel(px, py):
                tx, ty = int(px) // 256, int(py) // 256
                key = (tx, ty)
                if key not in self.tiles:
                    payload = self.cache.get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{tx}/{ty}.png")
                    self.tiles[key] = Image.open(BytesIO(payload)).convert("RGB")
                r, g, b = self.tiles[key].getpixel((int(px) % 256, int(py) % 256))
                return r * 256 + g + b / 256 - 32768
            ix, iy = math.floor(u), math.floor(v)
            dx, dy = u - ix, v - iy
            return (1-dy)*((1-dx)*pixel(ix,iy)+dx*pixel(ix+1,iy)) + dy*((1-dx)*pixel(ix,iy+1)+dx*pixel(ix+1,iy+1))
        except (AcquisitionError, OSError, ValueError, KeyError):
            self.failures += 1
            return None

    def prepare(self, radius, cells=32, snapshot=None):
        self.radius = radius
        if snapshot:
            self.grid, self.datum, self.provider = snapshot["grid"], snapshot["datum"], snapshot["provider"]
            self.available = snapshot["available"]
            if snapshot.get("radius") != radius or abs(snapshot.get("lat", self.frame.lat) - self.frame.lat) > 1e-7 or abs(snapshot.get("lon", self.frame.lon) - self.frame.lon) > 1e-7:
                raise ValueError("Elevation snapshot does not match radius/origin")
            return
        cells = min(cells, 8) if self.provider == "usgs" else cells
        grid = []
        missing = 0
        # Avoid hundreds of failing network calls if a DEM provider is unavailable.
        unavailable = False
        for iz in range(cells + 1):
            row = []
            for ix in range(cells + 1):
                value = None if unavailable else self.raw(-radius + ix * 2*radius/cells, -radius + iz * 2*radius/cells)
                self.samples += 1
                if value is None:
                    missing += 1
                    if self.failures >= 3 or self.provider == "none":
                        unavailable = True
                row.append(value)
            grid.append(row)
        values = [h for row in grid for h in row if h is not None]
        self.available = bool(values) and missing == 0
        # Partial DEM grids are rejected instead of introducing cliffs at missing cells.
        if missing:
            log.warning("terrain_flat_fallback", extra={"detail": f"{missing}/{self.samples} missing elevation samples"})
            self.grid = [[0.0] * (cells + 1) for _ in range(cells + 1)]
        else:
            self.datum = min(values)
            self.grid = [[h - self.datum for h in row] for row in grid]

    def height(self, x, z):
        """Piecewise planar interpolation agrees exactly with rendered triangles."""
        n = len(self.grid) - 1
        fx = max(0, min(n - 1e-8, (x + self.radius) / (2*self.radius) * n))
        fz = max(0, min(n - 1e-8, (z + self.radius) / (2*self.radius) * n))
        ix, iz = int(fx), int(fz)
        u, v = fx - ix, fz - iz
        a, b, c, d = self.grid[iz][ix], self.grid[iz][ix+1], self.grid[iz+1][ix], self.grid[iz+1][ix+1]
        if u + v <= 1:
            return a + u*(b-a) + v*(c-a)
        return d + (1-u)*(c-d) + (1-v)*(b-d)

    def dump(self):
        return {"provider": self.provider, "available": self.available, "datum": self.datum, "grid": self.grid,
                "radius": self.radius, "lat": self.frame.lat, "lon": self.frame.lon}
