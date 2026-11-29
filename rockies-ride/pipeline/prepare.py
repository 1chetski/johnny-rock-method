"""'Prepare map data': download the real terrain + road and plan the ride.

    python -m pipeline.prepare

Steps: Copernicus DEM -> OpenStreetMap Highway 93 N -> smooth route -> ride plan
(stretches + camera) -> Unreal landscapes + masks -> road / rails / trees layout.
Each step is skipped if its result already exists, so it can be re-run safely.
Delete the build/ folder to start completely fresh.
"""
from __future__ import annotations

import sys
import traceback

from pipeline.common import DATA, PLAN, STATE, TERRAIN, get_logger, load_config, write_json

log = get_logger("prepare")
STATUS = STATE / "prepare_state.json"


def _status(step, msg, status="running"):
    write_json(STATUS, {"status": status, "step": step, "message": msg})
    log.info("%s: %s", step, msg)


def main(force_plan: bool = False):
    cfg = load_config()
    from pipeline import fetch_dem, fetch_osm, route, plan, terrain, layout
    try:
        _status("1/6", "Downloading real elevation data (Copernicus DEM 30 m)...")
        fetch_dem.build_utm_dem(cfg)
        _status("2/6", "Downloading Highway 93 North, lakes and glaciers from OpenStreetMap...")
        osm = fetch_osm.fetch(cfg)
        if osm.get("TEST_ONLY"):
            raise RuntimeError("build/data/osm.json is test data. Delete it and build/data/route.npz, then try again.")
        _status("3/6", "Building the road centre line and height profile...")
        if not (DATA / "route.npz").exists():
            route.build(cfg)
        _status("4/6", "Choosing the real road stretches for each part of the class...")
        from pipeline.common import read_json
        old = read_json(PLAN / "plan.json", {})
        if old and old.get("sections_hash") != plan.sections_hash():
            log.info("Your sections changed since the last plan - planning the ride again")
            force_plan = True
        if force_plan or not (PLAN / "plan.json").exists():
            plan.plan("40", cfg)
        _status("5/6", "Making the Unreal landscapes and terrain masks (takes a few minutes)...")
        if force_plan or not (TERRAIN / "terrain_manifest.json").exists():
            terrain.build(cfg)
        _status("6/6", "Laying out the road, guard rails, rivers and forest...")
        layout.build(cfg)
        _status("done", "Map data ready. Next: open Unreal and run step1_setup.py (README step 7).", "done")
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        _status("error", str(e), "error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(force_plan="--replan" in sys.argv))
