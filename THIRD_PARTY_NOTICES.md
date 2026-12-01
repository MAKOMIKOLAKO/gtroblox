# Third-party notices

The source code is MIT licensed. Geographic data and reference images have separate
licenses; the code license does not relicense them. Each generation writes
`attribution.json` and `references.json` with provider, author and license information.
Distributing a generated place should include those files and the visible OSM credit.

## WorldLoader triangle construction

The triangle-to-two-wedges frame math in `campus/geometry.py` adapts
[WorldLoader's Modules/Triangle.lua](https://github.com/Klingaac/WorldLoader-Roblox-Plugin/blob/87a34b0ad9f5d4d66e093cdc0e04ff189bf0db78/Modules/Triangle.lua).
It was ported to Python, integrated with GEOS triangulation, and extended for
extruded building volumes and top-aligned terrain. No telemetry or other plugin
code was incorporated.

MIT License

Copyright (c) 2025 Klingaac

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Data and libraries

- OpenStreetMap: © OpenStreetMap contributors, [ODbL 1.0](https://www.openstreetmap.org/copyright).
  The exported geographic snapshot is an OSM-derived database. Retain attribution;
  applicable database sharing obligations remain in effect.
- Wikidata entity metadata: CC0. Wikimedia Commons photos: file-specific CC BY,
  CC BY-SA, CC0, or public domain, filtered at acquisition time. Thumbnails are
  included with author, source page and license links. No imagery is uploaded to Roblox.
- Terrarium elevation tiles: [Mapzen/Tilezen attribution and underlying sources](https://github.com/tilezen/joerd/blob/master/docs/attribution.md).
  USGS EPQS: US government public-domain elevation. Actual coverage/provider is recorded.
- Shapely: BSD-3-Clause; GEOS: LGPL-2.1; pyproj: MIT; PROJ: MIT;
  Pydantic: MIT; Pillow: MIT-CMU; NumPy (Shapely dependency): BSD-3-Clause;
  pytest: MIT. Their packages retain their own notices.
- Rojo is an optional, separately installed MPL-2.0 build tool. It is not vendored
  into this repository. Arnis and Arnis Roblox were researched, and no code from
  those Apache-2.0 projects is included.
