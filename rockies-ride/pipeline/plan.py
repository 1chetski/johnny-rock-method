"""Plan the ride: speeds, which real stretches of Highway 93 to use, and the
camera path for every frame.

* Speed follows effort (flat ~30 km/h, climbs 12-15, descents ~40, faster in
  SPRINT and slower in EASY intervals), eased over several seconds.
* Consecutive sections with the same kind of terrain ride one continuous piece
  of real road. Each piece is chosen by matching the real gradient to the class
  (flat valley / sustained climb / real descent / lakeside for the cool-down).
* The camera sits at 1.6 m in the middle of the right-hand lane, looks down the
  road, is heavily smoothed, never rolls and only has a tiny slow bob.

Writes build/plan/plan.json and build/plan/stretch_XX.csv (one row per frame,
Unreal units: centimetres, degrees).
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, asdict

import numpy as np
from scipy import ndimage

from engine import adapter
from pipeline.common import DATA, PLAN, get_logger, load_config, read_json, write_json
from pipeline import route as route_mod

log = get_logger("plan")
LOOK_AHEAD_M = 25.0


# ---------------------------------------------------------------------------
# Speed
# ---------------------------------------------------------------------------
def target_speed_kmh(cfg, sec: adapter.Section, t: float) -> float:
    r = cfg["ride"]
    state = None
    for a, b, st in sec.intervals:
        if a <= t < b:
            state = st
            break
    k = sec.kind
    if k == "climb":
        return {"sprint": r["speed_climb_sprint"], "easy": r["speed_climb"] - 1.5}.get(state, r["speed_climb"])
    if k == "descent":
        return r["speed_descent"]
    if k == "warmup":
        return r["speed_warmup"]
    if k == "cooldown":
        return r["speed_cooldown"]
    if k == "recovery":
        return r["speed_recovery"]
    if state == "sprint" or (k == "sprint" and state is None):
        return r["speed_sprint"]
    if state == "easy":
        return r["speed_easy"]
    if k == "tempo":
        return r["speed_tempo"]
    return r["speed_flat"]


def speed_profile(cfg, ss: adapter.SectionSet, fps: int) -> np.ndarray:
    """Speed in m/s for every frame of the ride, eased with an S-curve."""
    n = int(round(ss.total * fps))
    t = np.arange(n) / fps
    v = np.array([target_speed_kmh(cfg, ss.at(ti), ti) for ti in t]) / 3.6
    tau = cfg["ride"]["speed_ease_seconds"] / 3.0
    a = 1 - math.exp(-1 / (tau * fps))
    out = v.copy()
    for _ in range(2):                       # two first-order stages = gentle S-curve
        y = out[0]
        for i in range(n):
            y += a * (out[i] - y)
            out[i] = y
    return out


# ---------------------------------------------------------------------------
# Choosing real stretches
# ---------------------------------------------------------------------------
@dataclass
class Group:
    terrain: str
    sections: list            # section indices (1-based)
    t0: float
    t1: float


def make_groups(ss: adapter.SectionSet) -> list[Group]:
    groups: list[Group] = []
    for s in ss.sections:
        if groups and groups[-1].terrain == s.terrain:
            groups[-1].sections.append(s.index)
            groups[-1].t1 = s.end
        else:
            groups.append(Group(s.terrain, [s.index], s.start, s.end))
    return groups


TARGET = {"climb": 0.065, "descent": -0.055}


def _lake_distance(route: dict, osm: dict) -> np.ndarray:
    """Distance (m) from each road point to the nearest big lake shore."""
    from scipy.spatial import cKDTree
    pts = []
    for lake in osm.get("lakes", []):
        xy = np.c_[route_mod.to_utm([p[0] for p in lake["pts"]], [p[1] for p in lake["pts"]])]
        if len(xy) < 4:
            continue
        area = 0.5 * abs(np.dot(xy[:-1, 0], xy[1:, 1]) - np.dot(xy[1:, 0], xy[:-1, 1]))
        if area < 200_000:                  # ignore ponds (< 0.2 km²)
            continue
        pts.append(route_mod.resample(xy, 20.0))
    if not pts:
        return np.full(len(route["s"]), 1e6)
    tree = cKDTree(np.vstack(pts))
    return tree.query(np.c_[route["x"], route["y"]])[0]


def window_cost(terrain: str, g: np.ndarray, lake_d: np.ndarray | None) -> float:
    ag = np.abs(g)
    if terrain in ("flat", "lake"):
        c = ag.mean() * 100 + 2 * max(0.0, np.percentile(ag, 95) - 0.025) * 100
        if terrain == "lake" and lake_d is not None:
            c += (1 - np.mean(lake_d < 300)) * 6
        return c
    tgt = TARGET[terrain]
    c = np.abs(g - tgt).mean() * 100
    wrong = g < 0.02 if terrain == "climb" else g > -0.02
    c += 6 * wrong.mean()
    return c


def choose_stretch(route, terrain, dist_m, used, lake_d, step_m=25.0, override=None):
    s, grade = route["s"], route["grade"]
    ds = s[1] - s[0]
    n_win = int(math.ceil(dist_m / ds)) + 1
    if n_win >= len(s):
        raise RuntimeError("Ride piece longer than the whole road - check speeds/sections")
    g_smooth = ndimage.uniform_filter1d(grade, int(100 / ds))   # what a rider feels (100 m average)
    if override:
        i0 = int(override["start_km"] * 1000 / ds)
        d = 1 if override.get("direction", "north") == "north" else -1
        return {"i_start": i0, "dir": d, "cost": 0.0}
    best = None
    stride = max(1, int(step_m / ds))
    for d in (1, -1):
        for i0 in range(0, len(s) - n_win, stride):
            a, b = i0, i0 + n_win
            if d == -1:
                a, b = i0, i0 + n_win                  # same window, ridden southwards
            g = g_smooth[a:b] if d == 1 else -g_smooth[a:b][::-1]
            c = window_cost(terrain, g, lake_d[a:b] if lake_d is not None else None)
            for (ua, ub) in used:                      # don't ride the same road twice
                ov = max(0, min(b, ub) - max(a, ua))
                c += 50 * ov / n_win
            if best is None or c < best[0]:
                best = (c, a if d == 1 else b - 1, d)
    return {"i_start": best[1], "dir": best[2], "cost": float(best[0])}


# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------
def sun_angles(lat, lon, when_utc_hours: np.ndarray, doy: int):
    """Solar elevation and azimuth (degrees, azimuth from north clockwise). NOAA approximation."""
    g = 2 * math.pi / 365 * (doy - 1 + (when_utc_hours - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g)
                    - 0.040849 * np.sin(2 * g))
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    tst = when_utc_hours * 60 + eqt + 4 * lon
    ha = np.radians(tst / 4 - 180)
    la = math.radians(lat)
    cosz = np.sin(la) * np.sin(decl) + np.cos(la) * np.cos(decl) * np.cos(ha)
    zen = np.arccos(np.clip(cosz, -1, 1))
    az = np.degrees(np.arctan2(np.sin(ha), np.cos(ha) * np.sin(la) - np.tan(decl) * np.cos(la))) + 180
    return 90 - np.degrees(zen), az % 360


def camera_path(cfg, route, origin, i_start, direction, dist_m: np.ndarray, t_ride: np.ndarray):
    r = cfg["ride"]
    fps = r["fps"]
    s_all = route["s"]
    s0 = s_all[i_start]
    s = s0 + direction * dist_m
    look = s + direction * LOOK_AHEAD_M

    def at(arr, ss):
        return np.interp(ss, s_all, arr)

    cx, cy, cz = at(route["x"], s), at(route["y"], s), at(route["z"], s)
    # travel direction from a short central difference
    dx = at(route["x"], s + direction * 2) - at(route["x"], s - direction * 2)
    dy = at(route["y"], s + direction * 2) - at(route["y"], s - direction * 2)
    nrm = np.hypot(dx, dy) + 1e-9
    rx, ry = dy / nrm, -dx / nrm                       # right-hand side (drive on the right)
    off = cfg["road"]["lane_offset_m"]
    px, py = cx + rx * off, cy + ry * off
    lx, ly = at(route["x"], look) + rx * off, at(route["y"], look) + ry * off
    yaw = np.unwrap(np.arctan2(ly - py, lx - px))
    yaw = ndimage.gaussian_filter1d(yaw, r["heading_smoothing_s"] * fps * 0.6, mode="nearest")
    grade_ahead = (at(route["z"], s + direction * 30) - cz) / 30.0
    pitch = np.degrees(np.arctan(grade_ahead)) * 0.5 - 1.5
    pitch = ndimage.gaussian_filter1d(pitch, r["pitch_smoothing_s"] * fps * 0.6, mode="nearest")
    pitch = np.clip(pitch, -5, 4)
    sig = max(1.0, 0.3 * fps)
    px = ndimage.gaussian_filter1d(px, sig, mode="nearest")
    py = ndimage.gaussian_filter1d(py, sig, mode="nearest")
    bob = r["bob_cm"] / 100 * np.sin(2 * math.pi * t_ride / r["bob_period_s"])
    pz = cz + cfg["road"]["camera_height_m"] + bob

    ue_x = (px - origin[0]) * 100
    ue_y = -(py - origin[1]) * 100
    ue_z = pz * 100
    ue_yaw = -np.degrees(yaw)                          # UTM (north-up) -> Unreal (Y points south)
    yaw_rate = np.abs(np.gradient(np.degrees(yaw))) * fps
    return ue_x, ue_y, ue_z, ue_yaw, pitch, yaw_rate, (px, py)


# ---------------------------------------------------------------------------
def plan(variant: str = "40", cfg=None) -> dict:
    cfg = cfg or load_config()
    fps = cfg["ride"]["fps"]
    fade = cfg["ride"]["fade_seconds"]
    ss = adapter.load_sections("40")                    # the 35-min video is cut from the 40-min render
    route = route_mod.load()
    osm = read_json(DATA / "osm.json", {})
    lake_d = _lake_distance(route, osm)
    dem_info = read_json(DATA / "dem_info.json")
    origin = (round((dem_info["left"] + dem_info["width"] * dem_info["res_m"] / 2) / 1000) * 1000,
              round((dem_info["top"] - dem_info["height"] * dem_info["res_m"] / 2) / 1000) * 1000)
    v = speed_profile(cfg, ss, fps)
    n_total = len(v)
    groups = make_groups(ss)
    overrides = cfg.get("stretch_overrides", {})

    # split a group into its sections when no single real stretch fits well
    final_groups: list[Group] = []
    used: list = []
    picks = []
    queue = list(groups)
    while queue:
        g = queue.pop(0)
        f0 = max(0, int(round((g.t0 - fade / 2) * fps)))
        f1 = min(n_total, int(round((g.t1 + fade / 2) * fps)))
        dist = float(v[f0:f1].sum() / fps) + 2 * LOOK_AHEAD_M
        terrain = g.terrain
        ov = overrides.get(str(g.sections[0]))
        pick = choose_stretch(route, terrain, dist, used, lake_d if terrain == "lake" else None, override=ov)
        if terrain == "lake" and pick["cost"] > 4.5:           # no lakeside stretch fits: flat valley instead
            pick = choose_stretch(route, "flat", dist, used, None)
        limit = 2.0 if terrain in ("flat", "lake") else 2.5
        if pick["cost"] > limit and len(g.sections) > 1 and not ov:
            subs = [Group(terrain, [i], ss.sections[i - 1].start, ss.sections[i - 1].end) for i in g.sections]
            queue = subs + queue
            log.info("  sections %s: no single stretch fits well (score %.2f) - joining %d stretches with fades",
                     g.sections, pick["cost"], len(subs))
            continue
        ds = route["s"][1] - route["s"][0]
        a = pick["i_start"]
        b = a + pick["dir"] * int(dist / ds)
        used.append((min(a, b), max(a, b)))
        final_groups.append(g)
        picks.append((pick, f0, f1, dist))

    places = [p for p in osm.get("places", []) if p.get("name")]
    stretches = []
    for k, (g, (pick, f0, f1, dist)) in enumerate(zip(final_groups, picks)):
        t_ride = np.arange(f0, f1) / fps
        dist_m = np.cumsum(v[f0:f1]) / fps
        dist_m -= dist_m[0]
        x, y, z, yaw, pitch, yaw_rate, (px, py) = camera_path(cfg, route, origin, pick["i_start"], pick["dir"],
                                                             dist_m, t_ride)
        # sun: ride start -> start_time, ride end -> end_time (morning to midday)
        lc = cfg["light"]
        hh = lambda s_: int(s_[:2]) + int(s_[3:5]) / 60
        local = hh(lc["start_time"]) + (hh(lc["end_time"]) - hh(lc["start_time"])) * t_ride / ss.total
        import datetime as _dt
        doy = _dt.date.fromisoformat(lc["date"]).timetuple().tm_yday
        lon, lat = route_mod.to_lonlat(px.mean(), py.mean())
        elev, az = sun_angles(float(lat), float(lon), local - lc["utc_offset_hours"], doy)
        sun_yaw = az + 90.0
        sun_pitch = -elev
        rows = np.c_[np.arange(len(x)), x, y, z, yaw, pitch, np.zeros(len(x)), sun_yaw, sun_pitch]
        path = PLAN / f"stretch_{k + 1:02d}.csv"
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["frame", "x", "y", "z", "yaw", "pitch", "roll", "sun_yaw", "sun_pitch"])
            for r_ in rows:
                w.writerow([int(r_[0])] + [f"{val:.3f}" for val in r_[1:]])
        s_start = route["s"][pick["i_start"]]
        s_end = s_start + pick["dir"] * dist
        name = _nearest_name(places, float(lon), float(lat))
        st = {
            "id": k + 1, "terrain": g.terrain, "sections": g.sections,
            "ride_frame_start": f0, "ride_frame_end": f1, "frames": f1 - f0,
            "route_km_start": round(s_start / 1000, 3), "route_km_end": round(s_end / 1000, 3),
            "direction": "north" if pick["dir"] == 1 else "south",
            "match_score": round(pick["cost"], 3), "near": name,
            "avg_grade_pct": round(float((np.interp(s_end, route["s"], route["z"]) -
                                          np.interp(s_start, route["s"], route["z"])) / dist * 100), 2),
            "max_turn_deg_per_s": round(float(yaw_rate.max()), 1),
            "camera_csv": path.name,
            "bounds_utm": [float(px.min()), float(py.min()), float(px.max()), float(py.max())],
        }
        stretches.append(st)
        log.info("  stretch %d: sections %s on real road km %.1f-%.1f (%s, near %s), grade %.1f %%, fit %.2f",
                 st["id"], g.sections, st["route_km_start"], st["route_km_end"], st["direction"], name,
                 st["avg_grade_pct"], st["match_score"])

    out = {"fps": fps, "total_frames": n_total, "total_seconds": ss.total, "fade_seconds": fade,
           "origin_utm": origin, "engine": adapter.engine_source(), "sections_hash": sections_hash(),
           "sections": [s.to_dict() for s in ss.sections],
           "speed_kmh_per_second": [round(float(x) * 3.6, 2) for x in v[::fps]],
           "stretches": stretches}
    write_json(PLAN / "plan.json", out)
    return out


def sections_hash() -> str:
    import hashlib
    import json
    ss = adapter.load_sections("40")
    return hashlib.sha1(json.dumps([s.to_dict() for s in ss.sections], sort_keys=True).encode()).hexdigest()[:12]


def _nearest_name(places, lon, lat) -> str:
    best, bd = "Icefields Parkway", 1e9
    for p in places:
        d = math.hypot((p["lon"] - lon) * math.cos(math.radians(lat)), p["lat"] - lat)
        if d < bd and p.get("kind") in ("peak", "viewpoint", "attraction", "saddle", None):
            best, bd = p["name"], d
    return best


def ride_ranges(plan_: dict, variant: str, remove_index: int) -> list[tuple[int, int]]:
    """Ride frame ranges a variant needs. The 35-min ride skips one section
    (keeping half a fade on each side so the cut can cross-fade)."""
    n = plan_["total_frames"]
    if variant != "35":
        return [(0, n)]
    fps = plan_["fps"]
    half = int(plan_["fade_seconds"] * fps / 2)
    sec = plan_["sections"][remove_index - 1]
    a, b = int(round(sec["start"] * fps)), int(round(sec["end"] * fps))
    return [(0, min(n, a + half)), (max(0, b - half), n)]


if __name__ == "__main__":
    import sys
    plan(sys.argv[1] if len(sys.argv) > 1 else "40")
