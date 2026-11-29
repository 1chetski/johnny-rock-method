"""Turn the OpenStreetMap pieces of Highway 93 North into one smooth centre line
from Lake Louise to the Columbia Icefield, with a smoothed road height profile.

Output: build/data/route.npz  (x, y in UTM metres; s = distance along road;
z_dem = raw ground height; z = smoothed road surface height; grade)
"""
from __future__ import annotations

import heapq
import math

import numpy as np
from scipy import ndimage

from pipeline.common import DATA, get_logger, load_config, write_json
from pipeline.fetch_dem import UTM_EPSG, Dem

log = get_logger("route")

START = (51.447, -116.215)      # Hwy 93 N leaves the Trans-Canada near Lake Louise
END = (52.2195, -117.2235)      # Columbia Icefield Discovery Centre
STEP = 2.0                      # metres between centre-line points
MAX_GRADE = 0.10


def to_utm(lon, lat):
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:4326", f"EPSG:{UTM_EPSG}", always_xy=True)
    return tr.transform(np.asarray(lon), np.asarray(lat))


def to_lonlat(x, y):
    from pyproj import Transformer
    tr = Transformer.from_crs(f"EPSG:{UTM_EPSG}", "EPSG:4326", always_xy=True)
    return tr.transform(np.asarray(x), np.asarray(y))


def _shortest_path(ways: list[list[list[float]]], start_xy, end_xy) -> np.ndarray:
    """Dijkstra over all OSM road vertices (ways join where they share a point)."""
    key = lambda p: (round(p[0], 1), round(p[1], 1))       # 10 cm snapping in UTM
    coords: dict = {}
    adj: dict = {}
    for pts in ways:
        x, y = to_utm([p[0] for p in pts], [p[1] for p in pts])
        prev = None
        for px, py in zip(np.atleast_1d(x), np.atleast_1d(y)):
            k = key((px, py))
            coords[k] = (px, py)
            if prev is not None and prev != k:
                d = math.dist(coords[prev], coords[k])
                adj.setdefault(prev, []).append((k, d))
                adj.setdefault(k, []).append((prev, d))
            prev = k
    # join tiny gaps between pieces that don't share an exact vertex (< 25 m)
    from scipy.spatial import cKDTree
    keys = list(coords)
    pts = np.array([coords[k] for k in keys])
    ends = [k for k in keys if len(adj.get(k, [])) <= 1]
    tree = cKDTree(pts)
    for k in ends:
        for j in tree.query_ball_point(coords[k], 25.0):
            k2 = keys[j]
            if k2 != k and all(n != k2 for n, _ in adj.get(k, [])):
                d = math.dist(coords[k], coords[k2])
                adj.setdefault(k, []).append((k2, d))
                adj.setdefault(k2, []).append((k, d))
    s = keys[tree.query(start_xy)[1]]
    e = keys[tree.query(end_xy)[1]]
    dist = {s: 0.0}
    prev: dict = {}
    pq = [(0.0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == e:
            break
        if d > dist.get(u, 1e18):
            continue
        for v, w in adj.get(u, []):
            nd = d + w
            if nd < dist.get(v, 1e18):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    if e not in dist:
        raise RuntimeError("Could not join the OpenStreetMap road pieces into one route.")
    path = [e]
    while path[-1] != s:
        path.append(prev[path[-1]])
    path.reverse()
    return np.array([coords[k] for k in path])


def resample(xy: np.ndarray, step: float) -> np.ndarray:
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    s = np.arange(0, d[-1], step)
    return np.c_[np.interp(s, d, xy[:, 0]), np.interp(s, d, xy[:, 1])]


def limit_grade(z: np.ndarray, step: float, g: float) -> np.ndarray:
    z = z.copy()
    dz = g * step
    for _ in range(3):
        for i in range(1, len(z)):
            z[i] = np.clip(z[i], z[i - 1] - dz, z[i - 1] + dz)
        for i in range(len(z) - 2, -1, -1):
            z[i] = np.clip(z[i], z[i + 1] - dz, z[i + 1] + dz)
    return z


def build(cfg=None) -> dict:
    from pipeline import fetch_osm
    cfg = cfg or load_config()
    osm = fetch_osm.fetch(cfg)
    sx, sy = to_utm(START[1], START[0])
    ex, ey = to_utm(END[1], END[0])
    raw = _shortest_path([w["pts"] for w in osm["road"]], (float(sx), float(sy)), (float(ex), float(ey)))
    xy = resample(raw, STEP)
    # Smooth the line a little: removes OSM corner kinks but keeps real curves (hairpins too)
    xy = np.c_[ndimage.gaussian_filter1d(xy[:, 0], 3.0, mode="nearest"),
               ndimage.gaussian_filter1d(xy[:, 1], 3.0, mode="nearest")]
    xy = resample(xy, STEP)
    s = np.arange(len(xy)) * STEP
    dem = Dem()
    z_dem = dem.sample(xy[:, 0], xy[:, 1])
    # Real roads are smooth: average the 30 m ground height over ~150 m and cap grades
    z = ndimage.gaussian_filter1d(z_dem, 75.0 / STEP, mode="nearest")
    z = limit_grade(z, STEP, MAX_GRADE)
    z = ndimage.gaussian_filter1d(z, 15.0 / STEP, mode="nearest")
    grade = np.gradient(z, STEP)
    lon, lat = to_lonlat(xy[:, 0], xy[:, 1])
    np.savez_compressed(DATA / "route.npz", x=xy[:, 0], y=xy[:, 1], s=s, z_dem=z_dem, z=z, grade=grade,
                        lon=lon, lat=lat)
    info = {"length_km": float(s[-1] / 1000), "min_alt": float(z.min()), "max_alt": float(z.max()),
            "max_grade_pct": float(np.abs(ndimage.uniform_filter1d(grade, 250)).max() * 100)}
    write_json(DATA / "route_info.json", info)
    log.info("Route: %.1f km, %.0f-%.0f m, steepest 500 m average %.1f %%",
             info["length_km"], info["min_alt"], info["max_alt"], info["max_grade_pct"])
    return info


def load():
    r = np.load(DATA / "route.npz")
    return {k: r[k] for k in r.files}


if __name__ == "__main__":
    build()
