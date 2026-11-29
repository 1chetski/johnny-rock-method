"""TEST ONLY: writes a rough stand-in build/data/osm.json from hand-placed
waypoints, for testing the pipeline where OpenStreetMap can't be reached.
Never use for a real render - delete build/data/osm.json and route.npz after."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.common import DATA
W = [(51.447,-116.215),(51.50,-116.262),(51.57,-116.35),(51.62,-116.40),(51.665,-116.435),(51.69,-116.47),
     (51.715,-116.50),(51.76,-116.56),(51.83,-116.62),(51.91,-116.69),(51.967,-116.72),(52.03,-116.83),
     (52.08,-116.92),(52.12,-116.98),(52.16,-117.05),(52.20,-117.13),(52.2195,-117.2235)]
lake = [(51.66,-116.445),(51.675,-116.45),(51.685,-116.465),(51.675,-116.475),(51.66,-116.46),(51.66,-116.445)]
osm = {"road":[{"id":1,"name":"Icefields Parkway","ref":"93","pts":[[lo,la] for la,lo in W]}],
       "lakes":[{"name":"Bow Lake (test)","pts":[[lo,la] for la,lo in lake]}],"rivers":[],"glaciers":[],"forest":[],
       "places":[{"name":"Bow Summit (test)","kind":"saddle","lon":-116.50,"lat":51.715}], "TEST_ONLY": True}
(DATA/"osm.json").write_text(json.dumps(osm)); print("wrote TEST osm.json")
