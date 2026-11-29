"""Make the Unreal landscapes and terrain masks from the real elevation data.

* FAR landscape: the whole area (~120 km) at ~30 m - real mountains on the horizon.
* NEAR landscapes: 8 km detailed tiles (2 m) around every ridden stretch. The
  30 m data is smoothly up-sampled and given fine natural detail (more on steep
  rock, almost none on the valley floor); the road bed, ditches/embankments and
  lake beds are carved in so the road, water and camera sit exactly on the ground.
* MASKS (two RGBA textures per landscape) tell the Unreal material and the PCG
  forest where things go, by real altitude and slope:
    mask_a = R forest density, G snow, B glacier, A bare rock
    mask_b = R scree, G alpine meadow, B gravel, A water

Everything is written to build/terrain/ with terrain_manifest.json describing
where each landscape goes in Unreal (true scale, centimetres).
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from pipeline.common import DATA, PLAN, TERRAIN, get_logger, load_config, read_json, write_json
from pipeline import route as route_mod
from pipeline.fetch_dem import Dem

log = get_logger("terrain")
MASK_SIZE = 4096


def _fractal(shape, seed, octaves=6, base=64):
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = max(2, int(max(shape) / (base / 2 ** o)))
        g = rng.standard_normal((cells, cells)).astype(np.float32)
        up = ndimage.zoom(g, (shape[0] / cells, shape[1] / cells), order=3)[: shape[0], : shape[1]]
        out[: up.shape[0], : up.shape[1]] += amp * up
        total += amp
        amp *= 0.5
    return out / total


def _smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _poly_mask(polys_lonlat, left, top, spacing, size, buffer_px=0) -> np.ndarray:
    img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    for pts in polys_lonlat:
        x, y = route_mod.to_utm([p[0] for p in pts], [p[1] for p in pts])
        px = (np.atleast_1d(x) - left) / spacing
        py = (top - np.atleast_1d(y)) / spacing
        if px.max() < 0 or py.max() < 0 or px.min() > size or py.min() > size:
            continue
        d.polygon(list(zip(px.tolist(), py.tolist())), fill=255)
    m = np.asarray(img) > 0
    return ndimage.binary_dilation(m, iterations=buffer_px) if buffer_px else m


def _line_mask(lines_lonlat, left, top, spacing, size, width_px) -> np.ndarray:
    img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    for pts in lines_lonlat:
        x, y = route_mod.to_utm([p[0] for p in pts], [p[1] for p in pts])
        px = (np.atleast_1d(x) - left) / spacing
        py = (top - np.atleast_1d(y)) / spacing
        d.line(list(zip(px.tolist(), py.tolist())), fill=255, width=max(1, int(width_px)))
    return np.asarray(img) > 0


def slope_deg(z, spacing):
    gy, gx = np.gradient(z, spacing)
    return np.degrees(np.arctan(np.hypot(gx, gy))), gx, gy


def save_heightmap(z: np.ndarray, path) -> dict:
    """16-bit PNG + the numbers Unreal needs to place it at true height."""
    zmin, zmax = float(z.min()), float(z.max())
    zmid = (zmin + zmax) / 2
    # Unreal: height_cm = (value - 32768) / 128 * ScaleZ
    scale_z = max(1.0, math.ceil((zmax - zmid + 1) * 100 * 128 / 32000 * 100) / 100)
    v = np.clip(np.round(32768 + (z - zmid) * 100 * 128 / scale_z), 0, 65535).astype(np.uint16)
    Image.fromarray(v.astype("<u2")).save(path)
    return {"z_min_m": zmin, "z_max_m": zmax, "location_z_cm": round(zmid * 100, 1), "scale_z": scale_z}


def compute_masks(z, spacing, cfg, water, glacier, road_d, seed):
    t = cfg["terrain"]
    sl, gx, gy = slope_deg(z, spacing)
    n1 = _fractal(z.shape, seed, octaves=5, base=max(8, int(1500 / spacing)))      # km-scale variation
    n2 = _fractal(z.shape, seed + 1, octaves=4, base=max(4, int(200 / spacing)))    # clearings / patches
    north = np.clip(-gy / (np.hypot(gx, gy) + 1e-6), -1, 1)                         # 1 = north-facing
    rock = _smoothstep(34, 42, sl + 4 * n2)
    alt_snow = _smoothstep(t["snow_line_m"] - 120, t["snow_line_m"] + 250, z + 150 * n1 + 120 * north)
    snow = alt_snow * (1 - _smoothstep(40, 55, sl)) * np.clip(0.75 + 0.5 * n2, 0, 1)
    glac = glacier.astype(np.float32)
    scree = _smoothstep(24, 32, sl) * (1 - rock) * _smoothstep(t["treeline_m"] - 300, t["treeline_m"], z)
    tree_alt = 1 - _smoothstep(t["treeline_m"] - 200, t["tree_limit_m"], z + 80 * n1)
    forest = tree_alt * (1 - _smoothstep(28, 36, sl)) * _smoothstep(-0.35, 0.15, n2 + 0.3 * n1)
    road_clear = _smoothstep(9, 18, road_d)                    # verge kept open next to the road
    water_f = water.astype(np.float32)
    shore = ndimage.binary_dilation(water, iterations=max(1, int(6 / spacing))) & ~water
    forest *= road_clear * (1 - water_f) * (1 - shore) * (1 - glac) * (1 - snow) * (1 - rock)
    gravel = np.clip((road_d < 6.5).astype(np.float32) + shore * 0.8, 0, 1)
    snow *= (1 - glac)
    meadow = np.clip(1 - rock - scree - snow - glac - water_f - gravel, 0, 1)
    return forest, snow, glac, rock, scree, meadow, gravel, water_f


def write_masks(prefix, layers, size=MASK_SIZE):
    def pack(chs):
        arr = [np.asarray(Image.fromarray((np.clip(c, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.BILINEAR))
               for c in chs]
        return Image.fromarray(np.dstack(arr), "RGBA")
    pack(layers[:4]).save(TERRAIN / f"{prefix}_mask_a.png")
    pack(layers[4:]).save(TERRAIN / f"{prefix}_mask_b.png")


def build(cfg=None) -> dict:
    cfg = cfg or load_config()
    t = cfg["terrain"]
    dem = Dem()
    plan = read_json(PLAN / "plan.json")
    osm = read_json(DATA / "osm.json", {})
    route = route_mod.load()
    ox, oy = plan["origin_utm"]
    lakes = [l["pts"] for l in osm.get("lakes", [])]
    glaciers = [g["pts"] for g in osm.get("glaciers", [])]
    rivers = [r["pts"] for r in osm.get("rivers", [])]

    # ---- near tiles: cover every stretch's road with corridor_km each side ----
    npx = t["near_tile_px"]
    sp = t["near_spacing_m"]
    size_m = (npx - 1) * sp
    corridor = t["corridor_km"] * 1000
    tiles = []
    for st in plan["stretches"]:
        x0, y0, x1, y1 = st["bounds_utm"]
        # walk along the stretch box in tile-sized steps
        nx = max(1, math.ceil((x1 - x0 + 2 * corridor) / (size_m - 400)))
        ny = max(1, math.ceil((y1 - y0 + 2 * corridor) / (size_m - 400)))
        cx0 = (x0 + x1) / 2 - (nx - 1) * (size_m - 400) / 2
        cy0 = (y0 + y1) / 2 - (ny - 1) * (size_m - 400) / 2
        for i in range(nx):
            for j in range(ny):
                cx, cy = cx0 + i * (size_m - 400), cy0 + j * (size_m - 400)
                # skip if an existing tile already covers this one's road box well
                if any(abs(cx - tt["cx"]) < size_m * 0.3 and abs(cy - tt["cy"]) < size_m * 0.3 for tt in tiles):
                    continue
                tiles.append({"cx": round(cx), "cy": round(cy), "stretches": []})
    for st in plan["stretches"]:
        x0, y0, x1, y1 = st["bounds_utm"]
        for tt in tiles:
            if (abs((x0 + x1) / 2 - tt["cx"]) < size_m / 2 + (x1 - x0) / 2 and
                    abs((y0 + y1) / 2 - tt["cy"]) < size_m / 2 + (y1 - y0) / 2):
                tt["stretches"].append(st["id"])

    manifest = {"origin_utm": [ox, oy], "note": "Unreal X = east, Unreal Y = south, Z = real altitude (cm)",
                "landscapes": []}
    road_xy = np.c_[route["x"], route["y"]]
    road_z = route["z"]
    lane_half = cfg["road"]["lane_width_m"] + cfg["road"]["shoulder_width_m"]

    for k, tt in enumerate(tiles):
        name = f"near_{k + 1:02d}"
        left, top = tt["cx"] - size_m / 2, tt["cy"] + size_m / 2
        log.info("near tile %s: %.0f km wide at %.1f m, stretches %s", name, size_m / 1000, sp, tt["stretches"])
        z = dem.window(left, top, npx, sp)
        z_raw = z.copy()
        sl, _, _ = slope_deg(z, sp)
        # natural fine detail: rocky on steep ground, gentle on the valley floor
        detail = _fractal(z.shape, 100 + k, octaves=6, base=max(8, int(300 / sp)))
        amp = 0.4 + 2.2 * _smoothstep(15, 45, sl)
        # road: nearest centre-line point for every pixel
        inside = ((road_xy[:, 0] > left - 50) & (road_xy[:, 0] < left + size_m + 50) &
                  (road_xy[:, 1] < top + 50) & (road_xy[:, 1] > top - size_m - 50))
        road_d = np.full(z.shape, 1e4, np.float32)
        if inside.any():
            mark = np.zeros(z.shape, bool)
            zr = np.zeros(z.shape, np.float32)
            # densify to < 1 px so the line is continuous
            px = (road_xy[inside, 0] - left) / sp
            py = (top - road_xy[inside, 1]) / sp
            ii = np.clip(np.round(py).astype(int), 0, npx - 1)
            jj = np.clip(np.round(px).astype(int), 0, npx - 1)
            mark[ii, jj] = True
            zr[ii, jj] = road_z[inside]
            dist, (ni, nj) = ndimage.distance_transform_edt(~mark, return_indices=True)
            road_d = (dist * sp).astype(np.float32)
            zroad = zr[ni, nj]
            bed = zroad - 0.12                                         # road mesh sits 12 cm above
            w = 1 - _smoothstep(lane_half + 0.5, lane_half + 22, road_d)   # embankment / cut blend
            amp *= _smoothstep(lane_half + 4, 45, road_d)
            z = z * (1 - w) + bed * w
        z = z + detail * amp
        # lakes: beds below the water surface, deeper away from the shore
        water = _poly_mask(lakes, left, top, sp, npx)
        if water.any():
            lab, n = ndimage.label(water)
            dshore = ndimage.distance_transform_edt(water) * sp
            for li in range(1, n + 1):
                m = lab == li
                surf = float(np.percentile(z_raw[m], 25))
                z[m] = surf - 0.6 - np.minimum(dshore[m] * 0.08, 12)
        riv = _line_mask(rivers, left, top, sp, npx, 18 / sp)
        if riv.any():
            z[riv] -= 1.2
            water |= riv
        glacier = _poly_mask(glaciers, left, top, sp, npx)
        hm = save_heightmap(z, TERRAIN / f"{name}_height.png")
        layers = compute_masks(z, sp, cfg, water, glacier, road_d, seed=200 + k)
        write_masks(name, layers)
        manifest["landscapes"].append(_entry(name, left, top, sp, npx, ox, oy, hm, tt["stretches"]))

    # ---- far landscape: the whole region, slightly lowered under near tiles ----
    fpx = t["far_tile_px"]
    full_w, full_h = dem.w * dem.res, dem.h * dem.res
    fsp = max(dem.res, max(full_w, full_h) / (fpx - 1))
    fsize = (fpx - 1) * fsp
    left = dem.left + full_w / 2 - fsize / 2
    top = dem.top - full_h / 2 + fsize / 2
    log.info("far landscape: %.0f km wide at %.1f m", fsize / 1000, fsp)
    z = dem.window(left, top, fpx, fsp)
    lower = np.zeros_like(z)
    for e in manifest["landscapes"]:
        l2, t2 = e["utm_left"], e["utm_top"]
        s2 = e["size_m"]
        c0, r0 = int((l2 - left) / fsp), int((top - t2) / fsp)
        n = int(s2 / fsp)
        lower[max(0, r0):r0 + n, max(0, c0):c0 + n] = 1
    lower = ndimage.gaussian_filter(lower, 4 / max(1, fsp / 30))
    lower = (ndimage.binary_erosion(lower > 0.5, iterations=3)).astype(np.float32)
    z = z - 4.0 * ndimage.gaussian_filter(lower, 2)
    hm = save_heightmap(z, TERRAIN / "far_height.png")
    water = _poly_mask(lakes, left, top, fsp, fpx)
    glacier = _poly_mask(glaciers, left, top, fsp, fpx)
    layers = compute_masks(z, fsp, cfg, water, glacier, np.full(z.shape, 1e4, np.float32), seed=999)
    write_masks("far", layers)
    manifest["landscapes"].insert(0, _entry("far", left, top, fsp, fpx, ox, oy, hm, []))

    # lakes & rivers for the Water plugin (Unreal cm), only those near ridden road
    manifest["lakes"] = _water_bodies(osm, dem, ox, oy, manifest["landscapes"][1:])
    write_json(TERRAIN / "terrain_manifest.json", manifest)
    write_checklist(manifest)
    return manifest


def _entry(name, left, top, sp, px, ox, oy, hm, stretches):
    size = (px - 1) * sp
    return {
        "name": name, "heightmap": f"{name}_height.png", "mask_a": f"{name}_mask_a.png", "mask_b": f"{name}_mask_b.png",
        "resolution": px, "spacing_m": sp, "size_m": size, "utm_left": left, "utm_top": top,
        # Unreal: corner of the landscape (vertex 0,0) and its centre
        "corner_cm": [round((left - ox) * 100, 1), round((oy - top) * 100, 1)],
        "center_cm": [round((left + size / 2 - ox) * 100, 1), round((oy - (top - size / 2)) * 100, 1)],
        "scale_xy": round(sp * 100, 4), **hm, "stretches": stretches,
    }


def _water_bodies(osm, dem, ox, oy, near):
    out = []
    for lake in osm.get("lakes", []):
        x, y = route_mod.to_utm([p[0] for p in lake["pts"]], [p[1] for p in lake["pts"]])
        x, y = np.atleast_1d(x), np.atleast_1d(y)
        if not any(e["utm_left"] < x.mean() < e["utm_left"] + e["size_m"] and
                   e["utm_top"] - e["size_m"] < y.mean() < e["utm_top"] for e in near):
            continue
        area = 0.5 * abs(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1]))
        if area < 20_000:
            continue
        surface = float(np.percentile(dem.sample(x, y), 25))
        xy = route_mod.resample(np.c_[x, y], max(15.0, math.sqrt(area) / 40))
        out.append({"name": lake.get("name") or "Lake", "surface_cm": round(surface * 100, 1),
                    "points_cm": [[round((px - ox) * 100, 1), round((oy - py) * 100, 1)] for px, py in xy]})
    return out


def write_checklist(manifest):
    """A plain-English page with the exact numbers to type into Unreal's Landscape import."""
    lines = ["# Landscape import checklist", "",
             "In Unreal: **Selection Mode → Landscape → Manage → New → Import from File**. For each row:",
             "1. *Heightmap File*: pick the file from `rockies-ride/build/terrain/`.",
             "2. *Section Size* 63x63 Quads, *Sections Per Component* 2x2, *Number of Components* 32 x 32 "
             "(gives the resolution below).",
             "3. Type the *Location* and *Scale* exactly as shown, Rotation 0 0 0. Material: leave empty.",
             "4. Click **Import**. Then in the Details panel rename the landscape to the *Name*.",
             "", "Small differences don't matter: `step2_build.py` re-checks and moves each landscape into its exact place.",
             "", "| Name | File | Resolution | Location X | Location Y | Location Z | Scale X | Scale Y | Scale Z |",
             "|---|---|---|---|---|---|---|---|---|"]
    for e in manifest["landscapes"]:
        lines.append(f"| {e['name']} | {e['heightmap']} | {e['resolution']} x {e['resolution']} | {e['center_cm'][0]} | "
                     f"{e['center_cm'][1]} | {e['location_z_cm']} | {e['scale_xy']} | {e['scale_xy']} | {e['scale_z']} |")
    (TERRAIN / "LANDSCAPE_IMPORT_CHECKLIST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
