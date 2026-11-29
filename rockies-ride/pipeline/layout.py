"""Road, guard rail, river and tree layout for Unreal (written to build/terrain/).

road.json   - road pieces as points every 9 m (Unreal cm) for spline meshes, plus
              guard-rail runs where the ground beside the road drops away
              more than 3 m (steep slopes, embankments, lake and river banks).
trees_<tile>.csv - natural forest placement (used if the PCG graph can't be built
              in your Unreal version): Poisson-disc spacing, density from the
              real altitude/slope forest mask, species mix by altitude
              (lodgepole pine low in the valleys, Engelmann spruce higher up,
              thinner and smaller towards the tree line).
"""
from __future__ import annotations

import csv
import math

import numpy as np
from PIL import Image
from scipy import ndimage

from pipeline.common import DATA, PLAN, TERRAIN, get_logger, load_config, read_json, write_json
from pipeline import route as route_mod
from pipeline.fetch_dem import Dem

log = get_logger("layout")
SEG_M = 9.0          # one spline-mesh piece = 9 m (dashes: 3 m line, 6 m gap)


def road_layout(cfg=None):
    cfg = cfg or load_config()
    plan = read_json(PLAN / "plan.json")
    man = read_json(TERRAIN / "terrain_manifest.json")
    route = route_mod.load()
    dem = Dem()
    ox, oy = plan["origin_utm"]
    s_all = route["s"]
    half = cfg["road"]["lane_width_m"] + cfg["road"]["shoulder_width_m"]

    # road is built wherever a detailed tile is (so the road is visible far ahead)
    near = [e for e in man["landscapes"] if e["name"] != "far"]

    def in_near(x, y):
        return any(e["utm_left"] + 30 < x < e["utm_left"] + e["size_m"] - 30 and
                   e["utm_top"] - e["size_m"] + 30 < y < e["utm_top"] - 30 for e in near)

    s_samp = np.arange(0, s_all[-1], SEG_M)
    x = np.interp(s_samp, s_all, route["x"])
    y = np.interp(s_samp, s_all, route["y"])
    z = np.interp(s_samp, s_all, route["z"])
    keep = np.array([in_near(a, b) for a, b in zip(x, y)])
    pieces = []
    lab, n = ndimage.label(keep)
    for i in range(1, n + 1):
        idx = np.where(lab == i)[0]
        if len(idx) < 3:
            continue
        pts = [[round((x[j] - ox) * 100, 1), round((oy - y[j]) * 100, 1), round(z[j] * 100 + 2, 1)] for j in idx]
        pieces.append({"s_start_m": float(s_samp[idx[0]]), "points_cm": pts})

    # guard rails wherever the ground 9 m beside the road edge is > 3 m lower
    tx = np.gradient(x)
    ty = np.gradient(y)
    nrm = np.hypot(tx, ty) + 1e-9
    rx, ry = ty / nrm, -tx / nrm
    rails = []
    for side, sgn in (("right", 1), ("left", -1)):
        off = half + 0.6
        gx = x + sgn * rx * (half + 9)
        gy = y + sgn * ry * (half + 9)
        drop = z - dem.sample(gx, gy)
        need = (drop > 3.0) & keep
        need = ndimage.binary_closing(need, iterations=3)
        need = ndimage.binary_opening(need, iterations=2)
        lab, n = ndimage.label(need)
        for i in range(1, n + 1):
            idx = np.where(lab == i)[0]
            idx = np.arange(max(0, idx[0] - 3), min(len(x), idx[-1] + 4))   # run-out at the ends
            pts = [[round((x[j] + sgn * rx[j] * off - ox) * 100, 1), round((oy - (y[j] + sgn * ry[j] * off)) * 100, 1),
                    round(z[j] * 100, 1)] for j in idx]
            rails.append({"side": side, "points_cm": pts})

    # rivers for the Water plugin
    rivers = []
    for r in read_json(DATA / "osm.json", {}).get("rivers", []):
        rx_, ry_ = route_mod.to_utm([p[0] for p in r["pts"]], [p[1] for p in r["pts"]])
        xy = route_mod.resample(np.c_[np.atleast_1d(rx_), np.atleast_1d(ry_)], 40.0)
        if len(xy) < 3:
            continue
        inside = np.array([in_near(a, b) for a, b in xy])
        if not inside.any():
            continue
        xy = xy[inside]
        zz = ndimage.gaussian_filter1d(dem.sample(xy[:, 0], xy[:, 1]), 3) - 0.6
        if zz[0] < zz[-1]:                   # rivers flow downhill: keep the line monotonic
            xy, zz = xy[::-1], zz[::-1]
        zz = np.minimum.accumulate(zz)
        rivers.append({"name": r.get("name", "River"),
                       "points_cm": [[round((a - ox) * 100, 1), round((oy - b) * 100, 1), round(c * 100, 1)]
                                     for (a, b), c in zip(xy, zz)]})
    out = {"segment_m": SEG_M, "half_width_m": half, "pieces": pieces, "rails": rails, "rivers": rivers}
    write_json(TERRAIN / "road.json", out)
    log.info("road: %d pieces (%.1f km), %d guard-rail runs, %d rivers", len(pieces),
             sum(len(p["points_cm"]) for p in pieces) * SEG_M / 1000, len(rails), len(rivers))
    return out


def tree_scatter(cfg=None, max_trees_per_tile=600_000):
    """Poisson-disc-like scatter driven by the forest mask (fallback for PCG)."""
    cfg = cfg or load_config()
    man = read_json(TERRAIN / "terrain_manifest.json")
    t = cfg["terrain"]
    rng = np.random.default_rng(42)
    for e in man["landscapes"]:
        if e["name"] == "far":
            continue
        dens = np.asarray(Image.open(TERRAIN / e["mask_a"]))[..., 0] / 255.0
        hm = np.asarray(Image.open(TERRAIN / e["heightmap"])).astype(np.float32)
        z_m = (hm - 32768) / 128 * e["scale_z"] / 100 + e["location_z_cm"] / 100
        size_cm = e["size_m"] * 100
        cell = 450.0                                     # ~4.5 m between trees in dense forest
        n = int(size_cm / cell)
        gx, gy = np.meshgrid(np.arange(n), np.arange(n))
        px = (gx + rng.uniform(0.15, 0.85, gx.shape)) * cell       # jittered grid ≈ blue noise
        py = (gy + rng.uniform(0.15, 0.85, gy.shape)) * cell
        u = np.clip(px / size_cm * (dens.shape[1] - 1), 0, dens.shape[1] - 1).astype(int)
        v = np.clip(py / size_cm * (dens.shape[0] - 1), 0, dens.shape[0] - 1).astype(int)
        d = dens[v, u]
        # clumping: forests are patchy, not uniform
        c0 = rng.random((max(2, n // 12), max(2, n // 12)))
        clump = np.clip(ndimage.zoom(c0, (n / c0.shape[0], n / c0.shape[1]), order=3), 0, 1)[:n, :n]
        clump = np.pad(clump, ((0, n - clump.shape[0]), (0, n - clump.shape[1])), mode="edge")
        keep = rng.random(d.shape) < d * (0.55 + 0.6 * clump)
        hu = np.clip(px / size_cm * (hm.shape[1] - 1), 0, hm.shape[1] - 1).astype(int)
        hv = np.clip(py / size_cm * (hm.shape[0] - 1), 0, hm.shape[0] - 1).astype(int)
        alt = z_m[hv, hu]
        idx = np.flatnonzero(keep)
        if len(idx) > max_trees_per_tile:
            idx = rng.choice(idx, max_trees_per_tile, replace=False)
        rows = []
        for k in idx:
            a = alt.flat[k]
            # lodgepole pine dominates low valleys, spruce higher; smaller towards the tree line
            p_spruce = np.clip((a - 1500) / 500, 0.15, 0.9)
            species = "spruce" if rng.random() < p_spruce else "pine"
            near_line = np.clip((a - (t["treeline_m"] - 250)) / 400, 0, 1)
            scale = rng.uniform(0.75, 1.25) * (1 - 0.55 * near_line)
            rows.append((species, e["corner_cm"][0] + px.flat[k], e["corner_cm"][1] + py.flat[k], a * 100,
                         round(rng.uniform(0, 360), 1), round(scale, 3), round(rng.uniform(-2.5, 2.5), 2)))
        with open(TERRAIN / f"trees_{e['name']}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["species", "x_cm", "y_cm", "z_cm", "yaw", "scale", "tilt"])
            w.writerows((s, round(x_, 1), round(y_, 1), round(z_, 1), yw, sc, tl) for s, x_, y_, z_, yw, sc, tl in rows)
        log.info("trees %s: %d", e["name"], len(rows))


def route_map(cfg=None):
    """A small picture of the real route and the chosen stretches for the control panel."""
    plan = read_json(PLAN / "plan.json")
    route = route_mod.load()
    dem = Dem()
    z = dem.z[::4, ::4]
    gy, gx = np.gradient(z, dem.res * 4)
    shade = np.clip(0.55 + 0.5 * (gx * -0.7 + gy * 0.7) / (np.hypot(gx, gy) + 0.3), 0, 1)
    tint = np.clip((z - 1200) / 2400, 0, 1)
    rgb = np.dstack([shade * (0.55 + 0.45 * tint), shade * (0.62 + 0.38 * tint), shade * (0.55 + 0.45 * tint)])
    img = Image.fromarray((rgb * 255).astype(np.uint8))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    to_px = lambda xx, yy: ((xx - dem.left) / (dem.res * 4), (dem.top - yy) / (dem.res * 4))
    d.line([to_px(a, b) for a, b in zip(route["x"][::20], route["y"][::20])], fill=(255, 235, 190), width=2)
    colors = {"flat": (40, 140, 255), "climb": (230, 60, 40), "descent": (40, 200, 90), "lake": (0, 200, 200)}
    for st in plan["stretches"]:
        a, b = sorted((st["route_km_start"] * 1000, st["route_km_end"] * 1000))
        m = (route["s"] >= a) & (route["s"] <= b)
        d.line([to_px(p, q) for p, q in zip(route["x"][m][::5], route["y"][m][::5])], fill=colors[st["terrain"]], width=6)
        cx, cy = to_px(route["x"][m].mean(), route["y"][m].mean())
        d.text((cx + 8, cy - 6), str(st["id"]), fill=(255, 255, 255))
    img.thumbnail((900, 900))
    img.save(PLAN / "route_map.png")


def build(cfg=None):
    road_layout(cfg)
    tree_scatter(cfg)
    route_map(cfg)


if __name__ == "__main__":
    build()
