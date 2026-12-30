"""Find the top end of every piste section, so the map can draw it from top to bottom
(the map draws direction arrows along ski runs and snow park lines, pointing downhill).

Reads the piste lines in site/data/trails.json and the elevation tiles in site/tiles/dem (zoom 14),
and writes data_src/piste_tops.json: {id: [top end [lon, lat] of each part, or null]}, plus "flat":
runs whose ends differ by less than 10 m (link paths, flat traverses), which get no arrows.
tools/fetch_site_data.py then turns each part so it starts at its top. A part whose ends differ by
less than 3 m is left as it is. Running this again gives the same answer whichever way the lines point.
Rerun it, then the fetch script, when the office changes its piste lines.

Needs Pillow:  C:/Users/Owner/tools/video-venv/Scripts/python.exe tools/piste_tops.py
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(__file__))
from lift_bottoms import ROOT, elevation  # noqa: E402

FAMILIES = {"ski_trail", "snowpark"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with open(os.path.join(ROOT, "site", "data", "trails.json"), encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    with open(os.path.join(ROOT, "site", "data", "content", "en.json"), encoding="utf-8") as fh:
        names = {k: v["name"] for k, v in json.load(fh)["items"].items()}
    tops, flat, missing = {}, [], []
    for f in feats:
        p = f["properties"]
        if p["family"] not in FAMILIES:
            continue
        parts, ends = [], []
        for part in f["geometry"]["coordinates"]:
            a, b = part[0], part[-1]
            ea, eb = elevation(*a), elevation(*b)
            if ea is None or eb is None:
                parts.append(None)
                missing.append(names.get(p["id"], p["id"]))
                continue
            ends += [ea, eb]
            parts.append((a if ea >= eb else b) if abs(ea - eb) >= 3 else None)
        tops[p["id"]] = parts
        if not ends or max(ends) - min(ends) < 10:
            flat.append(p["id"])
    with open(os.path.join(ROOT, "data_src", "piste_tops.json"), "w", encoding="utf-8") as fh:
        json.dump({"about": "Top end [lon, lat] of each part of each piste, from the DEM (tools/piste_tops.py). "
                            "fetch_site_data.py draws each part from this end, so arrows point downhill. "
                            "null: the part is nearly level, left as it is. flat: no arrows.",
                   "made": time.strftime("%Y-%m-%d"), "tops": tops, "flat": flat}, fh, indent=1)
    print(f"pistes: {len(tops)}, parts: {sum(len(v) for v in tops.values())}, "
          f"level parts: {sum(x is None for v in tops.values() for x in v)}")
    if flat:
        print("nearly flat (no arrows):", ", ".join(names.get(i, i) for i in flat))
    if missing:
        print("no elevation for:", ", ".join(sorted(set(missing))))


if __name__ == "__main__":
    main()
