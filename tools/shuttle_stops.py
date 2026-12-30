"""Build the Free shuttles layer from the two shuttle networks' published timetables (GTFS).

The networks publish their timetables through Pysae, the live-tracking app they use:
  Morzine shuttles (lines A, C, D, E, N, U, UA, and Montriond's M and M bis)
  Les Gets Bus (lines A to E, the night shuttle and the park-and-ride shuttle)
All of them are free (morzine-avoriaz.com, lesgets.com, valleedaulps.com).

The layer is on when the map opens. Writes data_src/shuttles.json: one entry per stop, with its position, a name and a description
that holds the timetable from the build day to the end of the season. tools/fetch_site_data.py
adds those stops to site/data/. Stops on both sides of a road become one stop.
Also writes data_src/shuttle_routes.json: the path of each line (from the feeds' shapes.txt), simplified,
in the line's colour, and each trip's line and heading (the live times name only the trip). Each stop lists the routes whose buses call at it ("routes"), and the map draws
them when the stop is selected.

    python tools/shuttle_stops.py            (uses cache/gtfs/ when it is there)
    python tools/shuttle_stops.py --refresh  (downloads the timetables again)
Standard library only.
"""
import collections, csv, datetime, io, json, math, os, re, sys, unicodedata, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "cache", "gtfs")
OUT = os.path.join(ROOT, "data_src", "shuttles.json")
ROUTES_OUT = os.path.join(ROOT, "data_src", "shuttle_routes.json")
SIMPLIFY_M = 4          # route lines are simplified to within this many metres
FALLBACK_COLOR = "#0E7490"   # the layer's colour, for a line without route_color

NETWORKS = {
    "morzine": {
        "feed": "https://pysae.com/api/v2/groups/skibus_morzine-avoriaz/gtfs/pub",
        "live": "https://pysae.com/screen/#/skibus_morzine-avoriaz/all",
        "label": "Morzine shuttles",
        # Training runs for new drivers, not for passengers.
        "skip_routes": {"LIGNE MFORM", "Ligne Mbform"},
        "lines": {"A": "A", "C": "C", "D": "D", "E": "E", "LIGNE M": "M", "Ligne M Bis": "M bis",
                  "N": "N", "U": "U", "UA": "UA"},
        # Where a loop line goes, as the office's timetable names it.
        "via": {"D": "Les Udrezants", "E": "L'Erigné", "N": "the Nyon cable car", "U": "Le Pied de la Plagne"},
    },
    "lesgets": {
        "feed": "https://pysae.com/api/v2/groups/les-gets/gtfs/pub",
        "live": "https://pysae.com/screen/#/les-gets/all",
        "label": "Les Gets Bus",
        "skip_routes": set(),
        "lines": {"A": "A", "B": "B", "C": "C", "D": "D", "E": "E", "NN": "night shuttle", "P+R": "park and ride shuttle"},
        "via": {"A": "Les Cornuts and Moudon", "B": "Le Lac", "C": "Les Folliets", "D": "Le Rocher",
                "E": "Les Nants", "night shuttle": "the hamlets"},
    },
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def feed(key, refresh):
    path = os.path.join(CACHE, key + ".zip")
    if refresh or not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        req = urllib.request.Request(NETWORKS[key]["feed"], headers={"User-Agent": "morzine-map"})
        with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as fh:
            fh.write(r.read())
    z = zipfile.ZipFile(path)
    read = lambda name: list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")))
    return {n[:-4]: read(n) for n in z.namelist() if n.endswith(".txt")}


def clean_name(raw):
    """'59 Croix - Le Haut de la Croix' -> 'Le Haut de la Croix', 'Le Golf vers village' -> 'Le Golf'."""
    s = re.sub(r"\s+", " ", raw).strip()
    s = re.sub(r"^(?:\d+\s*(?:[^\W\d_]+\s*)?|M\s*)-\s*", "", s)   # route number and direction tag
    s = re.sub(r"\s*\(.*?\)", "", s)
    s = re.sub(r"\s+vers\s+.*$", "", s, flags=re.I)
    s = re.sub(r"\s+d[ée]part$", "", s, flags=re.I)
    s = re.sub(r"^Rd Point\b", "Rond point", s, flags=re.I)
    s = {"Pléney": "Le Pleney", "Prodains": "Les Prodains", "Lasarre": "Lassare", "Chantrey": "Chanterey",
         "Rond point de la Coutettaz": "Rond point de la Couttetaz", "Cascade d'ardent": "Cascade d'Ardent",
         "Lac": "Lac de Montriond", "La Glière/Le Pré": "Le Pré", "La Glière": "Le Pré", "Le Chateau": "Le Château",
         "Pont aux filles": "Pont aux Filles", "Ecole": "École"}.get(s, s)
    return s[:1].upper() + s[1:]


def metres(a, b):
    dx = (a[0] - b[0]) * 111320 * math.cos(math.radians(a[1]))
    return math.hypot(dx, (a[1] - b[1]) * 110540)


def simplify(pts, tol):
    """Douglas-Peucker on (lon, lat) points, with the tolerance in metres."""
    if len(pts) < 3:
        return pts
    k = math.cos(math.radians(pts[0][1]))
    xy = [(p[0] * 111320 * k, p[1] * 110540) for p in pts]
    keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = xy[a], xy[b]
        dx, dy = bx - ax, by - ay
        seg = dx * dx + dy * dy
        best, far = -1.0, None
        for i in range(a + 1, b):
            px, py = xy[i]
            t = 0 if seg == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / seg))
            d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > best:
                best, far = d, i
        if far is not None and best > tol:
            keep.add(far)
            stack += [(a, far), (far, b)]
    return [pts[i] for i in sorted(keep)]


def colour(raw):
    raw = (raw or "").strip().lstrip("#")
    return "#" + raw.upper() if re.fullmatch(r"[0-9A-Fa-f]{6}", raw) else FALLBACK_COLOR


def service_days(g, start):
    """service_id -> set of dates it runs, from `start` on."""
    days = collections.defaultdict(set)
    names = "monday tuesday wednesday thursday friday saturday sunday".split()
    for c in g.get("calendar", []):
        d = datetime.datetime.strptime(c["start_date"], "%Y%m%d").date()
        end = datetime.datetime.strptime(c["end_date"], "%Y%m%d").date()
        while d <= end:
            if d >= start and c[names[d.weekday()]] == "1":
                days[c["service_id"]].add(d)
            d += datetime.timedelta(days=1)
    for x in g.get("calendar_dates", []):
        d = datetime.datetime.strptime(x["date"], "%Y%m%d").date()
        if d < start:
            continue
        (days[x["service_id"]].add if x["exception_type"] == "1" else days[x["service_id"]].discard)(d)
    return days


def hm(t):
    h, m = int(t[:2]), int(t[3:5])
    return h * 60 + m


def fmt(m):
    return f"{m // 60}:{m % 60:02d}"


def times_text(mins):
    """Departures, with regular runs shortened: '8:00 to 9:00 every 10 min, 9:15, 9:30'."""
    mins = sorted(set(mins))
    out, i = [], 0
    while i < len(mins):
        j = i
        if i + 1 < len(mins):
            gap = mins[i + 1] - mins[i]
            while j + 1 < len(mins) and mins[j + 1] - mins[j] == gap:
                j += 1
        if j - i >= 3:   # at least four buses at the same interval
            out.append(f"{fmt(mins[i])} to {fmt(mins[j])} every {mins[i + 1] - mins[i]} min")
            i = j + 1
        else:
            out.append(fmt(mins[i]))
            i += 1
    return ", ".join(out)


def date_ranges(dates):
    dates, runs = sorted(dates), []
    for d in dates:
        if runs and (d - runs[-1][1]).days == 1:
            runs[-1][1] = d
        else:
            runs.append([d, d])
    label = lambda d: f"{d.day} {MONTHS[d.month - 1]}"
    span = lambda a, b: label(a) if a == b else (f"{a.day} to {label(b)}" if a.month == b.month else f"{label(a)} to {label(b)}")
    return " and ".join(span(a, b) for a, b in runs)


def join_words(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def build(key, refresh, start):
    net, g = NETWORKS[key], feed(key, refresh)
    stops = {s["stop_id"]: s for s in g["stops"]}
    route_info = {r["route_id"]: r for r in g["routes"]}
    days = service_days(g, start)
    by_trip = collections.defaultdict(list)
    for r in g["stop_times"]:
        by_trip[r["trip_id"]].append(r)

    # Departures per GTFS stop: (line, heading) -> date -> [minutes]
    deps = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
    trips = {}   # trip_id -> (line, heading, colour), for the live times (the live feed names only the trip)
    used = collections.defaultdict(set)   # (route_id, shape_id) -> GTFS stops its counted trips call at
    for t in g["trips"]:
        if t["route_id"] in net["skip_routes"] or not days.get(t["service_id"]):
            continue
        line = net["lines"][t["route_id"]]
        seq = sorted(by_trip[t["trip_id"]], key=lambda r: int(r["stop_sequence"]))
        if t.get("shape_id"):
            used[(t["route_id"], t["shape_id"])].update(r["stop_id"] for r in seq[:-1])   # where it can be boarded
        first, last = clean_name(stops[seq[0]["stop_id"]]["stop_name"]), clean_name(stops[seq[-1]["stop_id"]]["stop_name"])
        if first == last:
            heading = f"loop via {net['via'][line]}" if line in net["via"] else "loop"
        else:
            heading = f"to {last}"
        trips[t["trip_id"]] = (line, heading, colour(route_info[t["route_id"]].get("route_color")))
        for r in seq[:-1]:   # the last stop is where the bus arrives, not a departure
            for d in days[t["service_id"]]:
                deps[r["stop_id"]][(line, heading)][d].append(hm(r["departure_time"] or r["arrival_time"]))

    # One map stop for the stops on both sides of a road: same name within 150 m, or any two within 25 m.
    groups = []
    for sid in deps:
        s = stops[sid]
        pos, name = (float(s["stop_lon"]), float(s["stop_lat"])), clean_name(s["stop_name"])
        for grp in groups:
            if any(metres(pos, p) < (150 if name.casefold() == n.casefold() else 25) for p, n in grp["members"]):
                grp["members"].append((pos, name)); grp["ids"].append(sid); break
        else:
            groups.append({"members": [(pos, name)], "ids": [sid]})

    # Route lines: one per line and path actually used, simplified, in travel order (the shape's point
    # order is the bus's direction, and the map's arrows follow it). The same line on the same path is
    # kept once. A path the line also runs the other way round is kept once, marked "both".
    pts = collections.defaultdict(list)
    for p in g.get("shapes", []):
        pts[p["shape_id"]].append((int(p["shape_pt_sequence"]), float(p["shape_pt_lon"]), float(p["shape_pt_lat"])))
    line_order = list(net["lines"].values())
    routes, seen_geom, stop_routes = [], {}, collections.defaultdict(set)
    for route_id, shape_id in sorted(used, key=lambda rs: (line_order.index(net["lines"][rs[0]]), rs[1])):
        if not pts.get(shape_id):
            continue
        line = net["lines"][route_id]
        coords = [[round(x, 5), round(y, 5)] for x, y in simplify([(x, y) for _, x, y in sorted(pts[shape_id])], SIMPLIFY_M)]
        coords = [c for i, c in enumerate(coords) if i == 0 or c != coords[i - 1]]
        geom = (line, tuple(map(tuple, coords)))
        rkey = seen_geom.get(geom)
        back = seen_geom.get((line, geom[1][::-1])) if len(coords) > 1 and coords[0] != coords[-1] else None
        if back and not rkey:
            rkey = back
            next(r for r in routes if r["key"] == back)["both"] = True
        if not rkey:
            rkey = f"{key[0]}{len(routes) + 1}"
            seen_geom[geom] = rkey
            routes.append({"key": rkey, "network": net["label"], "line": line, "shape": shape_id,
                           "color": colour(route_info[route_id].get("route_color")), "coords": coords})
        for sid in used[(route_id, shape_id)]:
            stop_routes[sid].add(rkey)
    rank = {r["key"]: i for i, r in enumerate(routes)}

    out = []
    for grp in groups:
        names = collections.Counter(n for _, n in grp["members"])
        name = sorted(names, key=lambda n: (-names[n], len(n)))[0]
        lon = sum(p[0] for p, _ in grp["members"]) / len(grp["members"])
        lat = sum(p[1] for p, _ in grp["members"]) / len(grp["members"])
        table = collections.defaultdict(lambda: collections.defaultdict(list))
        for sid in grp["ids"]:
            for lh, per_day in deps[sid].items():
                for d, m in per_day.items():
                    table[lh][d] += m
        order = lambda lh: (list(net["lines"].values()).index(lh[0]), lh[1])
        lines = sorted({lh[0] for lh in table}, key=lambda l: list(net["lines"].values()).index(l))
        montriond = key == "morzine" and set(lines) <= {"M", "M bis"} and lat > 46.185
        village = "Montriond" if montriond else ("Les Gets" if key == "lesgets" else "Morzine")
        network = "Montriond shuttle" if montriond else net["label"]
        short = [l for l in lines if len(l) <= 6]
        named = short + [f"the {l}" for l in lines if len(l) > 6]
        if short:
            named[0] = ("Line " if len(short) == 1 else "Lines ") + named[0]
        named[0] = named[0][:1].upper() + named[0][1:]
        verb = "stops" if len(named) == 1 else "stop"
        parts = [f"This stop is on the free {network}. {join_words(named)} {verb} here. "
                 "The times below are for every day. Follow the buses live in the Pysae app."]
        for lh in sorted(table, key=order):
            line, heading = lh
            title = (f"Line {line}" if len(line) <= 6 else f"{line[:1].upper()}{line[1:]}") + f" {heading}"
            # Days with the same departures share one row.
            rows = collections.defaultdict(set)
            for d, m in table[lh].items():
                rows[tuple(sorted(set(m)))].add(d)
            body = [f"{date_ranges(ds)}: {times_text(m)}" for m, ds in sorted(rows.items(), key=lambda kv: min(kv[1]))]
            parts.append(title + "\n" + "\n".join(body))
        ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
        out.append({"id": f"shuttle-{key}-{slug}", "network": net["label"], "net": key, "lon": round(lon, 6),
                    "lat": round(lat, 6), "name": f"{name} shuttle stop", "village": village, "lines": lines,
                    "description": "\n\n".join(parts), "gtfs_stops": sorted(grp["ids"]),
                    "routes": sorted(set().union(*(stop_routes[i] for i in grp["ids"])), key=rank.get)})
    # Two different places with the same name get a number.
    seen = collections.Counter()
    if key == "morzine":   # Montriond's own stops get their own ids
        for s in out:
            if s["village"] == "Montriond":
                s["id"] = s["id"].replace("shuttle-morzine-", "shuttle-montriond-")
    for s in sorted(out, key=lambda s: (s["lat"], s["lon"])):
        seen[s["id"]] += 1
        if seen[s["id"]] > 1:
            s["id"] += f"-{seen[s['id']]}"
    return out, routes, trips


def main():
    refresh = "--refresh" in sys.argv
    today = datetime.date.today()
    stops, routes, trips = [], [], {}
    for key in NETWORKS:
        st, rt, trips[key] = build(key, refresh, today)
        stops += st
        routes += rt
    names = collections.Counter(s["name"] for s in stops)
    for s in stops:   # the same name in two villages: say which
        if names[s["name"]] > 1:
            s["name"] += f", {s['village']}"
    ids = collections.Counter(s["id"] for s in stops)
    assert max(ids.values()) == 1, [i for i, n in ids.items() if n > 1]
    data = {
        "about": "Free shuttle stops, made by tools/shuttle_stops.py from the networks' GTFS timetables "
                 "(published through Pysae). All these shuttles are free. Timetables cover every day from "
                 "the build date to the end of the season. Rerun the tool to refresh them.",
        "built": today.isoformat(),
        "sources": {k: v["feed"] for k, v in NETWORKS.items()},
        "family": "shuttles", "category": "shuttles", "color": "#0E7490", "icon": "airport_shuttle",
        "label": {"en-US": "Free shuttles", "fr-FR": "Navettes gratuites"},
        "stops": sorted(stops, key=lambda s: s["id"]),
    }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print(f"{len(stops)} stops written to {os.path.relpath(OUT, ROOT)}")
    with open(ROUTES_OUT, "w", encoding="utf-8") as fh:
        json.dump({"about": "Shuttle route lines, made by tools/shuttle_stops.py from the networks' GTFS shapes. "
                            f"One per line and path used by the timetables, simplified to {SIMPLIFY_M} m. "
                            "Stops in shuttles.json list their route keys. trips: each network's trip ids with "
                            "their line, heading and colour, for the live times.",
                   "built": today.isoformat(), "routes": routes, "trips": trips}, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(routes)} routes written to {os.path.relpath(ROUTES_OUT, ROOT)}")


if __name__ == "__main__":
    main()
