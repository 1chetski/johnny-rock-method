"""Shared helpers for the Rockies Ride Unreal Editor scripts (UE 5.4 or newer)."""
import json
import os

import unreal

PROJECT_DIR = os.path.abspath(unreal.Paths.project_dir())
RIDE_ROOT = os.path.abspath(os.path.join(PROJECT_DIR, "..", ".."))     # the rockies-ride folder
TERRAIN = os.path.join(RIDE_ROOT, "build", "terrain")
PLAN = os.path.join(RIDE_ROOT, "build", "plan")
ASSETS_JSON = os.path.join(RIDE_ROOT, "assets.json")

GAME = "/Game/Ride"
MAP = GAME + "/Maps/Icefields"
MAT = GAME + "/Materials"
TEX = GAME + "/Textures"
SEQ = GAME + "/Sequences"
MESH = GAME + "/Meshes"
PCG = GAME + "/PCG"

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def log(msg):
    unreal.log("[RockiesRide] " + str(msg))


def warn(msg):
    unreal.log_warning("[RockiesRide] " + str(msg))


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


def setp(obj, name, value, quiet=False):
    """set_editor_property that never stops the script - property names move between UE versions."""
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as e:  # noqa: BLE001
        if not quiet:
            warn("could not set %s.%s (%s)" % (obj.get_class().get_name(), name, e))
        return False


def first_attr(module, *names):
    for n in names:
        if hasattr(module, n):
            return getattr(module, n)
    return None


def ensure_dir(path):
    if not eal.does_directory_exist(path):
        eal.make_directory(path)


def find_actor(label):
    for a in actors.get_all_level_actors():
        if a.get_actor_label() == label:
            return a
    return None


def spawn(cls, label, location=(0, 0, 0), rotation=(0, 0, 0), folder="Ride"):
    a = find_actor(label)
    if a is None:
        a = actors.spawn_actor_from_class(cls, unreal.Vector(*location), unreal.Rotator(*rotation))
        a.set_actor_label(label)
    else:
        a.set_actor_location(unreal.Vector(*location), False, False)
        a.set_actor_rotation(unreal.Rotator(*rotation), False)
    try:
        a.set_folder_path(folder)
    except Exception:  # noqa: BLE001
        pass
    return a


def delete_actors_with_prefix(prefix):
    for a in actors.get_all_level_actors():
        if a.get_actor_label().startswith(prefix):
            actors.destroy_actor(a)


def rotator(roll=0.0, pitch=0.0, yaw=0.0):
    r = unreal.Rotator()
    r.roll, r.pitch, r.yaw = roll, pitch, yaw
    return r


# ---------------------------------------------------------------------------
# Finding your Fab / Megascans assets
# ---------------------------------------------------------------------------
SLOTS = {
    # surfaces: textures are looked up by keyword, suffixes _D / _N / _ORDp (Megascans naming)
    "surface_asphalt": ["asphalt", "road"],
    "surface_gravel": ["gravel", "pebble"],
    "surface_rock": ["cliff", "rock_face", "rock", "granite", "limestone"],
    "surface_scree": ["scree", "talus", "rubble", "stones"],
    "surface_meadow": ["meadow", "grass", "alpine"],
    "surface_forest_floor": ["forest_floor", "forest", "needles", "pine_needles", "moss"],
    "surface_snow": ["snow"],
    "surface_glacier": ["ice", "glacier", "frozen"],
    # meshes
    "tree_spruce": ["spruce", "engelmann", "fir", "picea"],
    "tree_pine": ["lodgepole", "pine", "pinus"],
    "grass_mesh": ["grass_clump", "wild_grass", "grass"],
    "flower_mesh": ["flower", "fireweed", "lupine", "daisy"],
    "rock_mesh": ["boulder", "rock"],
    "bird_skeletal": ["bird", "raven", "eagle", "crow"],
}


def _all_assets():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    return reg.get_assets_by_path("/Game", recursive=True)


def _cls(a):
    try:
        return str(a.asset_class_path.asset_name)
    except Exception:  # noqa: BLE001
        return str(a.asset_class)


def discover_assets():
    """Fill assets.json with the best match for each slot. Your own edits are kept."""
    found = load_json(ASSETS_JSON, {}) or {}
    assets = [a for a in _all_assets() if not str(a.package_path).startswith(GAME)]
    by_class = {}
    for a in assets:
        by_class.setdefault(_cls(a), []).append(a)

    def best(classes, words, extra=None):
        for w in words:
            for c in classes:
                for a in by_class.get(c, []):
                    n = str(a.asset_name).lower()
                    if w in n and (extra is None or extra(n)):
                        return str(a.package_name)
        return ""

    for slot, words in SLOTS.items():
        if found.get(slot):
            continue
        if slot.startswith("surface_"):
            d = best(["Texture2D"], words, lambda n: n.endswith(("_d", "_basecolor", "_albedo")) or "_d_" in n)
            nrm = best(["Texture2D"], words, lambda n: n.endswith(("_n", "_normal")) or "_n_" in n)
            ord_ = best(["Texture2D"], words, lambda n: "ord" in n or n.endswith(("_r", "_roughness")))
            found[slot] = {"albedo": d, "normal": nrm, "ord": ord_, "tile_m": 3.0 if "asphalt" in slot or "gravel" in slot else 4.0}
        elif slot == "bird_skeletal":
            found[slot] = best(["SkeletalMesh"], words)
        else:
            found[slot] = best(["StaticMesh"], words)
    save_json(ASSETS_JSON, found)
    missing = [k for k, v in found.items() if not v or (isinstance(v, dict) and not v.get("albedo"))]
    if missing:
        warn("Not found yet (add them from Fab, or type their paths into assets.json): " + ", ".join(missing))
    return found


def load(path):
    if not path:
        return None
    try:
        return unreal.load_asset(path)
    except Exception:  # noqa: BLE001
        return None
