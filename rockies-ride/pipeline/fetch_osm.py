"""Download Highway 93 North, lakes, rivers and glaciers from OpenStreetMap.

Data © OpenStreetMap contributors, available under the Open Database License
(ODbL) - https://www.openstreetmap.org/copyright (see CREDITS.md).
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from pipeline.common import DATA, get_logger, load_config, write_json
from pipeline.fetch_dem import bounds

log = get_logger("osm")
MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]


def _query(q: str) -> dict:
    data = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for attempt in range(3):
        for url in MIRRORS:
            try:
                log.info("asking OpenStreetMap (%s)", url.split("/")[2])
                req = urllib.request.Request(url, data=data, headers={"User-Agent": "rockies-ride/1.0"})
                with urllib.request.urlopen(req, timeout=300) as r:
                    return json.loads(r.read())
            except Exception as e:  # noqa: BLE001
                last = e
                log.info("  failed: %s", e)
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"OpenStreetMap could not be reached: {last}")


def fetch(cfg) -> dict:
    out = DATA / "osm.json"
    if out.exists():
        return json.loads(out.read_text())
    w, s, e, n = bounds(cfg)
    bb = f"{s},{w},{n},{e}"
    q = f"""
[out:json][timeout:240];
(
  way["highway"~"^(primary|trunk|secondary)$"]["ref"~"(^|;)\\s*93"]({bb});
  way["highway"~"^(primary|trunk)$"]["name"~"Icefields",i]({bb});
)->.road;
.road out geom;
(
  way["natural"="water"]({bb});
  relation["natural"="water"]({bb});
)->.water;
.water out geom;
way["waterway"="river"]({bb});
out geom;
(
  way["natural"="glacier"]({bb});
  relation["natural"="glacier"]({bb});
)->.ice;
.ice out geom;
(
  way["natural"="wood"]({bb});
  way["landuse"="forest"]({bb});
)->.forest;
.forest out geom;
(
  node["natural"="peak"]["name"]({bb});
  node["natural"="saddle"]["name"]({bb});
  node["tourism"~"viewpoint|attraction"]["name"]({bb});
);
out;
"""
    js = _query(q)
    res = {"road": [], "lakes": [], "rivers": [], "glaciers": [], "forest": [], "places": []}

    def ring(geom):
        return [[p["lon"], p["lat"]] for p in geom if p]

    for el in js.get("elements", []):
        tags = el.get("tags", {})
        if el["type"] == "node":
            res["places"].append({"name": tags.get("name"), "kind": tags.get("natural") or tags.get("tourism"),
                                  "lon": el["lon"], "lat": el["lat"], "ele": tags.get("ele")})
            continue
        if el["type"] == "way":
            pts = ring(el.get("geometry", []))
            rings = [pts]
        else:   # relation multipolygon: outer rings only
            rings = [ring(m.get("geometry", [])) for m in el.get("members", [])
                     if m.get("role") in ("outer", "") and m.get("geometry")]
        name = tags.get("name", "")
        if tags.get("highway"):
            res["road"].append({"id": el["id"], "name": name, "ref": tags.get("ref", ""), "pts": rings[0]})
        elif tags.get("waterway") == "river":
            res["rivers"].append({"name": name, "pts": rings[0]})
        elif tags.get("natural") == "water":
            for r in rings:
                if len(r) > 3:
                    res["lakes"].append({"name": name, "pts": r})
        elif tags.get("natural") == "glacier":
            for r in rings:
                if len(r) > 3:
                    res["glaciers"].append({"name": name, "pts": r})
        elif tags.get("natural") == "wood" or tags.get("landuse") == "forest":
            res["forest"].append({"pts": rings[0]})
    log.info("OSM: %d road pieces, %d lakes, %d rivers, %d glaciers, %d named places",
             len(res["road"]), len(res["lakes"]), len(res["rivers"]), len(res["glaciers"]), len(res["places"]))
    if not res["road"]:
        raise RuntimeError("Highway 93 was not found in OpenStreetMap for this area.")
    write_json(out, res)
    return res


if __name__ == "__main__":
    fetch(load_config())
