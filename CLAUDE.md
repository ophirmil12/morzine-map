# Morzine ski map: rules for developers

This file is for everyone who changes this repository, people and coding agents alike.
README.md explains how to run, update and publish the map. This file explains what must stay true.
Read it before you change anything in `site/`.

## What the map is for

- A 3D map of the ski runs and lifts of Morzine, Les Gets and Avoriaz, for the Morzine tourist office.
- Mainly for skiers on phones, on the mountain with weak signal and a cold battery.
- The map and the lifts come first. Every other feature must stay small and must not slow it down.

## Performance rules

The page must stay light on CPU, GPU, RAM, battery and mobile data. Before adding anything, ask
whether it costs work on every frame, every move or every minute. If it does, find a cheaper way.

**Network and data**
- First visit, usually on Wi-Fi: it may download a lot, because everything is then cached.
- Later visits must come from the cache: app files, tiles, fonts and libraries.
- No polling faster than what exists today:
  - live lift status: once on load, then every 5 minutes, only while the page is visible
  - location sharing: one request every 3 minutes, which both sends and receives, only while visible
  - mountain weather (`site/js/weather.js`): one request every 30 minutes, only while visible
  - pinned places (`site/js/places.js`): once on load, then at most every 15 minutes when the page comes back
  - live shuttle times and bus positions (`liveBus()` in `site/js/app.js`): only while a shuttle stop's card is
    open and the page is visible, once on open, then every 30 seconds. They stop when the card closes.
- Never send requests for areas outside the map. Tile sources with limited coverage need `bounds`
  (see `DEM_BOUNDS` in `site/js/app.js` and the contours source in `site/js/basemap.js`).
  The contour lines also read the tiles around each elevation tile, so `site/tiles/dem/` has a ring of
  tiny edge tiles around the area at zooms 12 to 14 (`tools/dem_ring_tiles.py`). Rerun it if the area changes.
- No analytics, trackers, ads or third-party widgets.
- Load no new libraries without a strong reason. Pin exact versions.

**Rendering, CPU and RAM**
- **Terrain:** one set of zoom 13 elevation tiles feeds both the 3D terrain and the hillshade.
  Do not raise it to zoom 14: that loads 30-40% more tiles, and zoom 14 hillshade shows stripes.
  Zoom 14 is only for desktop contour lines.
- **Phones:**
  - pixel ratio capped at 2 and no antialiasing
  - no contour lines
  - no hover effects
- **Work per frame or move:**
  - no heavy code in `move`/`render` handlers, which run on every frame
  - throttle with `requestAnimationFrame`
  - do not rebuild DOM lists on every move
- **GeoJSON:** do not call `setData` unless something visible changed (see `render()` in `site/js/share.js`).
- **Tilt and tiles:** keep the maximum tilt and the number of tiles in view in mind. High tilt loads
  about 3 times more tiles. MapLibre's "fewer far tiles" setting (`setSourceTileLodParams`) was tested and made nearby slopes blurry,
  so it is not used.
- **Timers:** use as few as possible. Nothing should run while the page is hidden.

**Battery**
- GPS only when needed: one position every 3 minutes for sharing, or the "my position" button.
- No continuous `watchPosition` unless the user turns on following.

**How to check a change**
- Test at 390x844 (phone) and 1440x900, with no console errors.
- Compare the number of tiles loaded at tilt 50 and 75 before and after the change.
- The tools in the README (Playwright with headless Edge) work for this.

## Caching and the service worker (`site/sw.js`)

- **Bump `VERSION`** in `site/sw.js` whenever any app file changes, or phones keep the old one.
- **New app files** go into the precache list there.
- **Every page visit is answered with the cached map.** A new standalone page must be excluded,
  like `terms/`, or it will show the map instead.
- **The terms page (`site/terms/`) and the admin link (`site/admin/`) are never cached.** They are not
  linked from the map and not indexed.
- **The service worker only runs off localhost**, or locally with `?sw=1`.
- **Base-map tiles are stored without OpenFreeMap's build** in their address (`tileKey()`), because
  OpenFreeMap publishes a new build about every week. A tile is fetched again only after 90 days, so
  phones do not download the area again for each build.

## Camera

- **The camera must never go inside the terrain.** `keepCameraAboveGround()` in `site/js/app.js`
  guards this through `map.transformCameraUpdate`.
- **Never call `jumpTo`/`easeTo` inside a `move` handler.** It stops running animations and gestures.
- **MapLibre is pinned to 5.6.0.** The camera guard uses two private MapLibre fields. Re-test the
  camera (2D/3D switch, flights, pinch at high tilt) before any upgrade.

## Layout and behaviour the office asked for

- Phones open in 2D (flat, no tilt): 3D halves the frame rate there. The 3D button turns it on.
- The map opens on Morzine village. Default layers: Ski runs, Lifts, Snow parks, Mountain restaurants,
  Toilets, Free shuttles, Pinned places.
- **Snow parks** are the office's own park lines (with live status), moved out of Ski runs. They are drawn
  like pistes, with one park marker each (`marker: true` in `LINE_GROUPS`, `site/js/app.js`). A tap on the
  marker opens the line's card.
- **Pinned places** (the House and others) live in the location Worker's database and are edited on
  the admin page. `site/js/places.js` fetches them once when the map opens (at most every 15 minutes),
  keeps a copy on the phone, and draws each with its own emoji and colour at every zoom.
- Phones:
  - The bottom panel can shrink to almost nothing.
  - The search box, share button and legend button sit in one row at the bottom.
- The legend closes when the user touches anything else. It has no nordic or snowshoe rows.
- There is no "i" credits button on the map and no credits line in the legend (the owner's choice,
  to save space). The full credits are on the terms page (`site/terms/`). Note: the OpenStreetMap
  licence asks for its credit to be reachable from the map. This was raised and the owner decided.
- **Hidden settings:** 5 taps on the Morzine logo open a box with two switches. Both turn off at
  midnight, French time:
  - "ignore live lift status"
  - "location sharing after hours"
- **Mountain weather:** a small chip in the top-right corner with an icon, the temperature and ⛰️.
  It shows the top of the slopes (Avoriaz, 1,800 m): Météo-France forecasts through Open-Meteo.
- **Lifts:** grey direction arrows and grey name labels along the lines.
- **Ski runs:** solid arrowheads in the run's colour point downhill (grey on closed runs). Nearly level runs
  and snowshoe routes get none. They must stay different from the lifts' open chevrons.
- **Free shuttles:** a selected stop shows the routes of every line that can be boarded there, in each
  line's own colour with a white edge, under the runs and lifts. Its card shows a coloured badge per line.
  The routes go away when the card closes. `site/data/shuttle_routes.json` is fetched only when the first
  stop is selected, and it is in the service worker's precache, so it works offline.
  The card lists the next 6 buses: timetable clock times in black (worked out on the phone from the timetable in
  `shuttle_routes.json`, so it works offline) and live minutes until the bus comes in green, from the location Worker's `/bus` (it
  passes on Pysae's live feed, which only has buses already on their trip). The same answer puts the buses of
  the stop's lines on the map, as tags in the line's colour with a bus symbol and the line's name. A tap on a bus says how old its position is.
  The stop icons are white-ish with a teal edge and a teal bus (`INVERTED` in `site/js/icons.js`). Each stop's
  card ends with a link to the lesgets.com free shuttles page (`MORE_URL` in `tools/shuttle_stops.py`).
- **A tap on empty map closes the selected item's card**, the same as "Back to list".
- **Three arrow styles must stay different:** lifts have open grey chevrons, ski runs solid triangles in the
  run's colour, and bus routes a disc in the line's colour with a white chevron (route lines are in travel order).
- **Home screen:** `site/manifest.webmanifest` (Android) and the apple-* tags in `index.html`
  (iPhone), named "Morzine Map", skier icon on the logo navy. `tools/make_app_icons.py` redraws the icons.
- **Live status colours:** closed lines are grey and dashed. The update time is green under 10
  minutes, yellow under 30, red when older. If the status cannot be loaded, the map works as before.

## Location sharing (`site/js/share.js`, `server/live-location/`)

- **On by default after a one-time notice.** It can be switched off in the legend or with the button.
- **Hours:** it works from 6:00 to 20:00, French time. After hours it works only with the hidden switch.
- **Offline people:** someone whose last position is older than 7 minutes is drawn in light purple,
  labelled like "10 min" or "1 hour".
- **Emergency record:** every position for 2 hours, one per 20 minutes for 2 days, then deleted.
  Nobody sees it in the app. `server/live-location/EMERGENCY.md` explains how to look someone up.
- **Server:** a Cloudflare Worker with a D1 database, on the free plan. Keep the request rate low
  enough to stay inside it.
- **Updating the Worker:** paste `worker.js` in the Cloudflare dashboard. The D1 console needs
  one-line SQL without comments.
- **Admin page:** a second Worker (`morzine-admin`, built from `server/live-location/admin/` by
  `tools/build_admin_worker.py`). Its Cloudflare Access login is ready but OFF for now (owner's choice): it
  switches on when the Worker variables `TEAM_DOMAIN` and `POLICY_AUD` are set. Turn it on before real
  visitors share their position, since the admin shows everyone's positions. It never adds weight to the map:
  the map site only has a small `/admin/` link page. It can switch sharing off for everyone
  (the public Worker then answers `disabled`). Never move admin data or code into `site/`.

## Data

- **Source:** the tourist office's site, used with their permission. Prefer their colours, icons
  and texts over our own.
- **Updates:** `tools/fetch_site_data.py` rebuilds `site/data/` from cached responses.
- **Never execute the original site's JavaScript.** `tools/nuxt_parse.py` reads it as text.
- **Our own corrections live in `data_src/`** and are applied by the fetch script. Do not hand-edit `site/data/`.
  - `mountain_food.json`: the Mountain restaurants group
  - `snowparks.json`: the Snow parks group (office line ids, and what was left out and why)
  - `toilets.json`: the Toilets group: the office's five, plus hand-checked ones from OpenStreetMap
    with their OSM ids
  - `shuttles.json`: the Free shuttles group (Morzine, Montriond and Les Gets stops, with short descriptions:
    the card lists the next buses itself). Made by `tools/shuttle_stops.py` from the networks' GTFS feeds on
    Pysae. Each stop keeps its network and GTFS stop ids for the live times. The timetables
    start on the day the tool runs, so rerun it (then the fetch script) when the networks change their times
    or for a new season. Each stop lists the keys of the routes that board there (`routes`).
  - `shuttle_routes.json`: the bus routes, also made by `tools/shuttle_stops.py`: one line per line and path
    (the feeds' `shapes.txt`), in the line's colour, simplified to 4 m, plus each trip's line and heading. The
    fetch script turns it into `site/data/shuttle_routes.json` (the routes, a stop id to route keys map, and
    the tables the next buses need: each stop's GTFS ids, each trip's line, and the timetable as trip patterns).
  - `ski_descriptions_en.json`: piste and lift texts
  - `ski_fixes_2027.json`: lift and piste changes for winter 2026-27
  - `lift_bottoms.json`: bottom station of each lift (made by `tools/lift_bottoms.py` from the
    elevation data). Lift lines are turned to run bottom to top, so the direction arrows point up.
    Nearly flat carpets and rope tows are marked `flat` and get no arrows.
  - `piste_tops.json`: top end of each piste line (made by `tools/piste_tops.py` from the elevation data).
    Piste lines are turned to run top to bottom, so their arrows point downhill. Runs with less than 10 m
    between their ends are marked `flat` and get no arrows.
- **Winter only for now.** English only for now. French texts are kept in `cold_storage/`.

## Text

- **Every visible text goes through i18n:** `site/i18n/en.json`, and `data/content/en.json` for
  names and descriptions. The map will be translated later.
- **Style:** short, plain sentences, written for skiers.
  - no em or en dashes
  - no semicolons
  - no sentence fragments

## Publishing

- **A push to `main` publishes `site/`** through GitHub Actions: two jobs, build then deploy.
- **After every push, check the deploy:**
  - the run in the Actions tab succeeded
  - the live site serves the new `sw.js` `VERSION`
