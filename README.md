# UT Knoxville Simulator

Walk, bike and explore a 3D model of the University of Tennessee, Knoxville campus in your browser. It runs on any computer or phone and needs no install.

This is an unofficial fan project. It is not affiliated with or endorsed by the University of Tennessee.

## Play

Open the live site (GitHub Pages link in the repo's About box), or run it yourself:

```
python3 -m http.server 8000
```

Then go to http://localhost:8000. The page needs to come from a web server; opening `index.html` straight from your file browser won't load the campus data.

## What's in here

| File | What it is |
|---|---|
| `index.html` | Page, menus, HUD |
| `game.js` | The whole game (three.js r128, loaded from cdnjs) |
| `campus.json` | Buildings, roads, terrain, trees, props, bus routes, all in local metres |
| `ground.jpg`, `roofs.jpg` | Aerial photo, used for the "Aerial photo" ground setting |
| `splat.jpg` | Ground-type map (grass, dirt, pavement, asphalt) for the detailed ground |
| `scripts/` | The Python pipeline that built `campus.json` from the raw data |

Controls: WASD or arrow keys to move, Shift to run, B for bike, V for first person, M for the map, P for photo mode. On phones, use the on-screen joystick.

## Data sources and credits

- **Map data** © OpenStreetMap contributors, available under the [Open Database License](https://www.openstreetmap.org/copyright). `campus.json` is derived from OpenStreetMap, so that file is also under the ODbL.
- **Elevation, building heights, trees, light poles**: USGS 3D Elevation Program 2016 LiDAR (TN Eastern TN LiDAR 2016), public domain.
- **Aerial photo**: USDA NAIP imagery, public domain.
- **Bus routes and stops**: Knoxville Area Transit GTFS feed, under the CDLA-Permissive-1.0 licence.
- **Shop names**: OpenStreetMap.

## Rebuilding the data

The scripts in `scripts/` were run in this order: `process.py`, `augment.py`, `enrich.py`, `lidar_raster.py`, `lidar_build.py`, `poles.py`, `scanmesh.py`, `bridges.py`, `features.py`, `splat.py`, `transit.py`, `shops.py`, `bridgefix.py`. They need Python with numpy, laspy, pyproj and Pillow. They have hard-coded input paths at the top, so edit those to point at your own downloads (Overpass exports, USGS LAZ tiles, NAIP image, KAT GTFS).

## Licence

Code (`index.html`, `game.js`, `scripts/`) is under the MIT License; see `LICENSE`. Data files are under the licences of their sources listed above.

Pull requests are welcome: missing buildings, better facades, fixes.
