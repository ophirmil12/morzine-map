"""Write a ring of edge tiles around the elevation tiles, for the desktop contour lines.

maplibre-contour (site/js/basemap.js) also reads the 8 neighbours of every elevation tile, so that the
lines join across tile edges. Around the edge of the area (DEM_BOUNDS) those neighbours did not exist,
and each one was a 404 in the console. This writes them for the contour zooms (12 to 14): each ring
tile repeats the nearest edge row, column or corner pixel of the real tile next to it. The library reads
only a 1-pixel buffer from a neighbour, so the lines at the edge stay right, and these tiles compress to
almost nothing. The map draws nothing outside DEM_BOUNDS, so they never show. The real tiles are the ones
inside the bbox of metadata.json. Ring tiles that already exist are left as they are, so it can be rerun.

    python tools/dem_ring_tiles.py      (needs Pillow)
"""
import json
import math
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEM = os.path.join(ROOT, "site", "tiles", "dem")
ZOOMS = range(12, 15)   # basemap.js CONTOURS: majorMinZoom 12 to demMaxZoom 14


def tile_range(bbox, z):
    """Tiles covering bbox (west, south, east, north) at zoom z: x0, x1, y0, y1."""
    n = 2 ** z
    tx = lambda lon: int((lon + 180) / 360 * n)
    ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return tx(bbox[0]), tx(bbox[2]), ty(bbox[3]), ty(bbox[1])


def main():
    with open(os.path.join(DEM, "metadata.json"), encoding="utf-8") as fh:
        bbox = json.load(fh)["bbox"]
    written = 0
    for z in ZOOMS:
        zdir = os.path.join(DEM, str(z))
        x0, x1, y0, y1 = tile_range(bbox, z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                assert os.path.exists(os.path.join(zdir, str(x), f"{y}.png")), f"missing real tile {z}/{x}/{y}"
        for x in range(x0 - 1, x1 + 2):
            for y in range(y0 - 1, y1 + 2):
                if x0 <= x <= x1 and y0 <= y <= y1 or os.path.exists(os.path.join(zdir, str(x), f"{y}.png")):
                    continue
                sx, sy = min(max(x, x0), x1), min(max(y, y0), y1)   # the real tile next to it
                src = Image.open(os.path.join(zdir, str(sx), f"{sy}.png")).convert("RGB")
                w, h = src.size
                # The edge that touches this tile: a column (east/west), a row (north/south) or a corner pixel.
                left = 0 if x < sx else (w - 1 if x > sx else None)
                top = 0 if y < sy else (h - 1 if y > sy else None)
                box = (left if left is not None else 0, top if top is not None else 0,
                       left + 1 if left is not None else w, top + 1 if top is not None else h)
                tile = src.crop(box).resize((w, h), Image.NEAREST)
                os.makedirs(os.path.join(zdir, str(x)), exist_ok=True)
                tile.save(os.path.join(zdir, str(x), f"{y}.png"), optimize=True)
                written += 1
    print(f"ring tiles written: {written}")


if __name__ == "__main__":
    sys.exit(main())
