"""STEP 2 - run inside the Unreal Editor after importing the landscapes:
Tools > Execute Python Script... > step2_build.py

Builds everything else in /Game/Ride/Maps/Icefields:
  landscapes checked & placed exactly, sky / sun / clouds / haze, camera exposure,
  the road (asphalt, dashed yellow centre line, white edges, gravel shoulders),
  guard rails, turquoise glacial lakes and rivers, PCG forest, wind, a few birds,
  and one Level Sequence (camera + sun) per stretch of the ride.
It can be run again at any time - it replaces what it built before.
"""
import csv
import math
import os
import tomllib

import unreal

import ride_ue as R

with open(os.path.join(R.RIDE_ROOT, "config.toml"), "rb") as _f:
    CFG = tomllib.load(_f)
MAN = R.load_json(os.path.join(R.TERRAIN, "terrain_manifest.json"))
ROAD = R.load_json(os.path.join(R.TERRAIN, "road.json"))
PLAN = R.load_json(os.path.join(R.PLAN, "plan.json"))
ASSETS = R.load_json(R.ASSETS_JSON, {}) or {}


def V(x, y, z):
    return unreal.Vector(float(x), float(y), float(z))


# ---------------------------------------------------------------------------
# 1. Landscapes
# ---------------------------------------------------------------------------
def place_landscapes():
    lands = [a for a in R.actors.get_all_level_actors() if isinstance(a, unreal.LandscapeProxy)]
    if not lands:
        raise RuntimeError("No landscapes found. Import them first (LANDSCAPE_IMPORT_CHECKLIST.md).")
    todo = list(MAN["landscapes"])
    for a in lands:
        origin, extent = a.get_actor_bounds(False)
        # match by size first, then by nearest centre
        best = min(todo, key=lambda e: abs(e["size_m"] * 50 - extent.x) * 10 +
                   math.hypot(e["center_cm"][0] - origin.x, e["center_cm"][1] - origin.y))
        todo.remove(best)
        a.set_actor_label("Landscape_" + best["name"])
        # exact corner and height
        loc = a.get_actor_location()
        dx = best["corner_cm"][0] - (origin.x - extent.x)
        dy = best["corner_cm"][1] - (origin.y - extent.y)
        dz = best["z_min_m"] * 100 - (origin.z - extent.z)
        if abs(dx) > 5 or abs(dy) > 5 or abs(dz) > 20:
            R.log("moving %s by %.0f, %.0f, %.0f cm" % (best["name"], dx, dy, dz))
            a.set_actor_location(V(loc.x + dx, loc.y + dy, loc.z + dz), False, False)
        mi = R.load(R.MAT + "/MI_Landscape_" + best["name"])
        if mi:
            R.setp(a, "landscape_material", mi)
        R.setp(a, "cast_shadow", True, quiet=True)
        if best["name"] == "far":
            R.setp(a, "lod_distribution_setting", 3.0, quiet=True)
        R.setp(a, "enable_nanite", True, quiet=True)
        try:
            a.set_folder_path("Ride/Landscapes")
        except Exception:  # noqa: BLE001
            pass
        if not todo:
            break
    if todo:
        R.warn("Landscapes not imported yet: " + ", ".join(e["name"] for e in todo))


# ---------------------------------------------------------------------------
# 2. Sky, sun, clouds, haze, exposure, wind
# ---------------------------------------------------------------------------
def atmosphere():
    sky = R.spawn(unreal.SkyAtmosphere, "Sky Atmosphere", folder="Ride/Lighting")
    sc = sky.get_component_by_class(unreal.SkyAtmosphereComponent)
    R.setp(sc, "mie_scattering_scale", 0.0052)            # a touch of distant mountain haze
    R.setp(sc, "aerial_pespective_view_distance_scale", 1.0, quiet=True)
    R.setp(sc, "height_fog_contribution", 1.0, quiet=True)

    sun = R.spawn(unreal.DirectionalLight, "Sun", rotation=(0, -40, 120), folder="Ride/Lighting")
    lc = sun.get_component_by_class(unreal.DirectionalLightComponent)
    R.setp(lc, "mobility", unreal.ComponentMobility.MOVABLE)
    R.setp(lc, "intensity", 110000.0)                    # lux, real summer sun
    R.setp(lc, "atmosphere_sun_light", True)
    R.setp(lc, "light_source_angle", 0.5357)              # true size of the sun's disc
    R.setp(lc, "cast_cloud_shadows", True, quiet=True)
    R.setp(lc, "dynamic_shadow_distance_movable_light", 30000.0, quiet=True)

    sl = R.spawn(unreal.SkyLight, "Sky Light", folder="Ride/Lighting")
    slc = sl.get_component_by_class(unreal.SkyLightComponent)
    R.setp(slc, "mobility", unreal.ComponentMobility.MOVABLE)
    R.setp(slc, "real_time_capture", True)

    cl = R.spawn(unreal.VolumetricCloud, "Volumetric Clouds", folder="Ride/Lighting")
    cc = cl.get_component_by_class(unreal.VolumetricCloudComponent)
    R.setp(cc, "layer_bottom_altitude", 4.6)               # km above sea level: fair-weather cumulus over the peaks
    R.setp(cc, "layer_height", 3.0)
    cm = R.load("/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst")
    if cm:
        R.setp(cc, "material", cm)

    fog = R.spawn(unreal.ExponentialHeightFog, "Height Fog", location=(0, 0, 160000), folder="Ride/Lighting")
    fc = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    R.setp(fc, "fog_density", 0.0035)
    R.setp(fc, "fog_height_falloff", 0.06)
    R.setp(fc, "start_distance", 3000.0)
    R.setp(fc, "volumetric_fog", True)
    R.setp(fc, "volumetric_fog_extinction_scale", 0.4, quiet=True)
    R.setp(fc, "volumetric_fog_distance", 8000.0, quiet=True)

    ppv = R.spawn(unreal.PostProcessVolume, "Camera Look", folder="Ride/Lighting")
    R.setp(ppv, "unbound", True)
    s = ppv.get_editor_property("settings")
    def pp(name, value):
        R.setp(s, "override_" + name, True, quiet=True)
        R.setp(s, name, value, quiet=True)
    # natural exposure: like a real camera's auto exposure, slow and in a narrow daylight range
    pp("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
    pp("auto_exposure_min_brightness", 12.5)
    pp("auto_exposure_max_brightness", 15.5)
    pp("auto_exposure_speed_up", 0.6)
    pp("auto_exposure_speed_down", 0.6)
    pp("auto_exposure_bias", 0.0)
    pp("local_exposure_highlight_contrast_scale", 0.85)
    pp("local_exposure_shadow_contrast_scale", 0.9)
    # honest lens: no flares, no fringing, no grain, faint natural vignette, very light motion blur
    pp("lens_flare_intensity", 0.0)
    pp("scene_fringe_intensity", 0.0)
    pp("film_grain_intensity", 0.0)
    pp("vignette_intensity", 0.15)
    pp("bloom_intensity", 0.2)
    pp("motion_blur_amount", CFG["render"]["motion_blur_amount"])
    pp("motion_blur_max", 1.5)
    pp("depth_of_field_fstop", 8.0)
    pp("camera_iso", 100.0)
    pp("camera_shutter_speed", 400.0)
    # Lumen at high quality
    pp("dynamic_global_illumination_method", unreal.DynamicGlobalIlluminationMethod.LUMEN)
    pp("reflection_method", unreal.ReflectionMethod.LUMEN)
    pp("lumen_scene_lighting_quality", 2.0)
    pp("lumen_scene_detail", 2.0)
    pp("lumen_final_gather_quality", 2.0)
    pp("lumen_reflection_quality", 2.0)
    pp("lumen_scene_view_distance", 100000.0)
    pp("lumen_max_trace_distance", 100000.0)
    ppv.set_editor_property("settings", s)

    wind = R.spawn(unreal.WindDirectionalSource, "Gentle Wind", rotation=(0, 0, 225), folder="Ride/Lighting")
    wc = wind.get_component_by_class(unreal.WindDirectionalSourceComponent)
    R.setp(wc, "strength", 0.25)
    R.setp(wc, "speed", 0.3)
    R.setp(wc, "min_gust_amount", 0.05)
    R.setp(wc, "max_gust_amount", 0.25)
    return sun


# ---------------------------------------------------------------------------
# 3. Road and guard rails (spline meshes along the real road)
# ---------------------------------------------------------------------------
def _new_mesh_asset(name, build):
    path = R.MESH + "/" + name
    if R.eal.does_asset_exist(path):
        return unreal.load_asset(path)
    try:
        dm = unreal.DynamicMesh()
        build(dm, unreal.GeometryScriptPrimitiveOptions())
        opts = unreal.GeometryScriptCreateNewStaticMeshAssetOptions()
        R.setp(opts, "enable_nanite", False, quiet=True)
        R.setp(opts, "enable_collision", False, quiet=True)
        res = unreal.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dm, path, opts)
        mesh = res[0] if isinstance(res, (tuple, list)) else res
        R.eal.save_loaded_asset(mesh)
        return mesh
    except Exception as e:  # noqa: BLE001
        R.warn("Geometry Script not available (%s) - using a simple plane/cube instead" % e)
        return None


def road_mesh():
    seg = ROAD["segment_m"] * 100
    width = ROAD["half_width_m"] * 200

    def build(dm, o):
        unreal.GeometryScript_Primitives.append_rectangle_xy(
            dm, o, unreal.Transform(location=V(seg / 2, 0, 0)), seg, width, 24, 14)
    return _new_mesh_asset("SM_RoadSegment", build) or unreal.load_asset("/Engine/BasicShapes/Plane")


def rail_mesh():
    seg = ROAD["segment_m"] * 100
    P = unreal.GeometryScript_Primitives
    base = R.first_attr(unreal.GeometryScriptPrimitiveOriginMode, "BASE", "Base")

    def build(dm, o):
        P.append_box(dm, o, unreal.Transform(location=V(seg / 2, 0, 62)), seg, 8, 32, 24, 1, 1, base)   # W-beam
        for x in (100, 550):                                                                          # posts
            P.append_box(dm, o, unreal.Transform(location=V(x, 6, -40)), 15, 15, 120, 1, 1, 1, base)
    return _new_mesh_asset("SM_GuardRail", build) or unreal.load_asset("/Engine/BasicShapes/Cube")


def _spline_run(points, mesh, material, prefix, scale=(1, 1), folder="Ride/Road", z_offset=0.0):
    n = 0
    seg_cm = ROAD["segment_m"] * 100
    for i in range(len(points) - 1):
        p0 = V(*points[i])
        p1 = V(*points[i + 1])
        prev = V(*points[max(0, i - 1)])
        nxt = V(*points[min(len(points) - 1, i + 2)])
        t0 = (p1 - prev)
        t1 = (nxt - p0)
        t0 = t0 * (seg_cm / max(1.0, t0.length()))
        t1 = t1 * (seg_cm / max(1.0, t1.length()))
        a = R.actors.spawn_actor_from_class(unreal.SplineMeshActor, V(p0.x, p0.y, p0.z + z_offset))
        a.set_actor_label("%s_%05d" % (prefix, i))
        try:
            a.set_folder_path(folder)
        except Exception:  # noqa: BLE001
            pass
        c = a.get_component_by_class(unreal.SplineMeshComponent)
        c.set_static_mesh(mesh)
        c.set_forward_axis(unreal.SplineMeshAxis.X, False)
        c.set_start_and_end(V(0, 0, 0), t0, p1 - p0, t1, False)
        c.set_start_scale(unreal.Vector2D(*scale), False)
        c.set_end_scale(unreal.Vector2D(*scale), True)
        if material:
            c.set_material(0, material)
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        n += 1
    return n


def build_road():
    R.delete_actors_with_prefix("Road_")
    R.delete_actors_with_prefix("Rail_")
    mesh = road_mesh()
    mat = R.load(R.MAT + "/M_RideRoad")
    is_plane = mesh.get_name() == "Plane"
    scale = (ROAD["half_width_m"] * 2, 1) if is_plane else (1, 1)
    total = 0
    with unreal.ScopedSlowTask(len(ROAD["pieces"]), "Building the road") as task:
        task.make_dialog(True)
        for k, piece in enumerate(ROAD["pieces"]):
            task.enter_progress_frame(1)
            total += _spline_run(piece["points_cm"], mesh, mat, "Road_%02d" % k, scale)
    rmesh = rail_mesh()
    rmat = R.load(R.MAT + "/M_RideGuardRail")
    for k, rail in enumerate(ROAD["rails"]):
        _spline_run(rail["points_cm"], rmesh, rmat, "Rail_%03d" % k, folder="Ride/GuardRails")
    R.log("road: %d pieces, %d guard-rail runs" % (total, len(ROAD["rails"])))


# ---------------------------------------------------------------------------
# 4. Glacial lakes and rivers (Water plugin)
# ---------------------------------------------------------------------------
TURQUOISE = {"absorption": unreal.LinearColor(0.35, 0.06, 0.05, 1),   # rock flour: milky turquoise
             "scattering": unreal.LinearColor(0.03, 0.22, 0.24, 1)}


def turquoise_material(body):
    comp = body.get_component_by_class(unreal.WaterBodyComponent)
    try:
        base = comp.get_editor_property("water_material")
    except Exception:  # noqa: BLE001
        return
    if not base:
        return
    path = R.MAT + "/MI_GlacialWater_" + body.get_class().get_name()
    if R.eal.does_asset_exist(path):
        mi = unreal.load_asset(path)
    else:
        mi = R.asset_tools.create_asset(path.split("/")[-1], R.MAT, unreal.MaterialInstanceConstant,
                                        unreal.MaterialInstanceConstantFactoryNew())
        R.mel.set_material_instance_parent(mi, base)
        for names, val in ((("Absorption", "Absorption Coefficients", "WaterAbsorption"), TURQUOISE["absorption"]),
                           (("Scattering", "Scattering Coefficients", "WaterScattering"), TURQUOISE["scattering"])):
            for n in names:
                if R.mel.set_material_instance_vector_parameter_value(mi, n, val):
                    break
        R.eal.save_loaded_asset(mi)
    R.setp(comp, "water_material", mi)


def build_water():
    R.delete_actors_with_prefix("Lake_")
    R.delete_actors_with_prefix("River_")
    R.delete_actors_with_prefix("WaterZone_")
    for e in MAN["landscapes"]:
        if e["name"] == "far":
            continue
        z = R.spawn(unreal.WaterZone, "WaterZone_" + e["name"], location=(e["center_cm"][0], e["center_cm"][1], 0),
                    folder="Ride/Water")
        R.setp(z, "zone_extent", unreal.Vector2D(e["size_m"] * 100, e["size_m"] * 100), quiet=True)
    for k, lake in enumerate(MAN.get("lakes", [])):
        pts = lake["points_cm"]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        body = R.spawn(unreal.WaterBodyLake, "Lake_%02d_%s" % (k, lake["name"].replace(" ", "")),
                       location=(cx, cy, lake["surface_cm"]), folder="Ride/Water")
        spl = body.get_water_spline()
        spl.clear_spline_points(False)
        for p in pts:
            spl.add_spline_point(V(p[0], p[1], lake["surface_cm"]), unreal.SplineCoordinateSpace.WORLD, False)
        spl.set_closed_loop(True, False)
        spl.update_spline()
        R.setp(body.get_component_by_class(unreal.WaterBodyComponent), "affects_landscape", False, quiet=True)
        turquoise_material(body)
    for k, riv in enumerate(ROAD.get("rivers", [])):
        pts = riv["points_cm"]
        body = R.spawn(unreal.WaterBodyRiver, "River_%02d" % k, location=tuple(pts[0]), folder="Ride/Water")
        spl = body.get_water_spline()
        spl.clear_spline_points(False)
        for p in pts:
            spl.add_spline_point(V(*p), unreal.SplineCoordinateSpace.WORLD, False)
        spl.update_spline()
        R.setp(body.get_component_by_class(unreal.WaterBodyComponent), "affects_landscape", False, quiet=True)
        turquoise_material(body)
    R.log("water: %d lakes, %d rivers" % (len(MAN.get("lakes", [])), len(ROAD.get("rivers", []))))


# ---------------------------------------------------------------------------
# 5. Forest - PCG graph (density from the real altitude/slope forest mask),
#    with an automatic fallback to the pre-computed natural scatter.
# ---------------------------------------------------------------------------
def _pcg_class(*names):
    for n in names:
        c = getattr(unreal, n, None)
        if c is not None:
            return c
    raise RuntimeError("PCG node not in this Unreal version: " + "/".join(names))


def _edge(graph, a, b, out_labels=("Out",), in_labels=("In",)):
    for ol in out_labels:
        for il in in_labels:
            try:
                if graph.add_edge(a, ol, b, il):
                    return
            except Exception:  # noqa: BLE001
                continue
    raise RuntimeError("could not connect PCG nodes %s -> %s" % (a.get_name(), b.get_name()))


def build_pcg_graph(tile, spruce, pine):
    name = "PCG_Forest_" + tile["name"]
    path = R.PCG + "/" + name
    if R.eal.does_asset_exist(path):
        R.eal.delete_asset(path)
    factory = R.first_attr(unreal, "PCGGraphFactory")
    graph = R.asset_tools.create_asset(name, R.PCG, unreal.PCGGraph, factory() if factory else None)
    add = lambda cls: graph.add_node_of_type(cls)

    sampler, ss = add(_pcg_class("PCGSurfaceSamplerSettings"))
    R.setp(ss, "points_per_squared_meter", 0.05)
    R.setp(ss, "point_extents", V(180, 180, 100))
    R.setp(ss, "looseness", 1.0)
    tex_node, ts = add(_pcg_class("PCGTextureSamplerSettings", "PCGGetTextureDataSettings"))
    mask = R.load(R.TEX + "/" + os.path.splitext(tile["mask_a"])[0])
    R.setp(ts, "texture", mask)
    R.setp(ts, "use_absolute_transform", True, quiet=True)
    size = tile["size_m"] * 100
    R.setp(ts, "transform", unreal.Transform(location=V(tile["center_cm"][0], tile["center_cm"][1], 0),
                                             scale=V(size / 100, size / 100, 1)), quiet=True)
    R.setp(ts, "color_channel", unreal.PCGTextureColorChannel.RED, quiet=True)
    inter, _ = add(_pcg_class("PCGInnerIntersectionSettings", "PCGIntersectionSettings"))
    noise, ns = add(_pcg_class("PCGAttributeNoiseSettings"))
    R.setp(ns, "mode", unreal.PCGAttributeNoiseMode.MULTIPLY, quiet=True)
    R.setp(ns, "noise_min", 0.35)
    R.setp(ns, "noise_max", 1.0)
    dfilt, ds = add(_pcg_class("PCGDensityFilterSettings"))
    R.setp(ds, "lower_bound", 0.3)
    R.setp(ds, "upper_bound", 1.0)
    prune, _ = add(_pcg_class("PCGSelfPruningSettings"))
    xf, xs = add(_pcg_class("PCGTransformPointsSettings"))
    R.setp(xs, "rotation_max", unreal.Rotator(2.5, 2.5, 360), quiet=True)
    R.setp(xs, "rotation_min", unreal.Rotator(-2.5, -2.5, 0), quiet=True)
    R.setp(xs, "scale_min", V(0.75, 0.75, 0.75))
    R.setp(xs, "scale_max", V(1.3, 1.3, 1.3))
    R.setp(xs, "uniform_scale", True, quiet=True)
    spawn, sps = add(_pcg_class("PCGStaticMeshSpawnerSettings"))
    sel = sps.get_editor_property("mesh_selector_parameters")
    entries = []
    for mesh, w in ((spruce, 60), (pine, 40)):
        if not mesh:
            continue
        e = unreal.PCGMeshSelectorWeightedEntry()
        d = e.get_editor_property("descriptor")
        R.setp(d, "static_mesh", mesh)
        R.setp(d, "cast_shadow", True, quiet=True)
        e.set_editor_property("descriptor", d)
        e.set_editor_property("weight", w)
        entries.append(e)
    sel.set_editor_property("mesh_entries", entries)

    inp = graph.get_input_node()
    out = graph.get_output_node()
    _edge(graph, inp, sampler, ("Landscape", "In", "Input"), ("Surface", "In"))
    _edge(graph, sampler, inter)
    _edge(graph, tex_node, inter)
    _edge(graph, inter, noise)
    _edge(graph, noise, dfilt, ("Out",), ("In",))
    _edge(graph, dfilt, prune, ("InsideFilter", "Out"), ("In",))
    _edge(graph, prune, xf)
    _edge(graph, xf, spawn)
    _edge(graph, spawn, out, ("Out",), ("Out", "In"))
    R.eal.save_loaded_asset(graph)
    return graph


def forest_with_pcg(spruce, pine):
    for e in MAN["landscapes"]:
        if e["name"] == "far":
            continue
        graph = build_pcg_graph(e, spruce, pine)
        size = e["size_m"] * 100
        vol = R.spawn(unreal.PCGVolume, "Forest_" + e["name"], location=(e["center_cm"][0], e["center_cm"][1],
                                                                          e["location_z_cm"]), folder="Ride/Forest")
        vol.set_actor_scale3d(V(size / 200, size / 200, 400000 / 200))
        comp = vol.get_component_by_class(unreal.PCGComponent)
        comp.set_graph(graph)
        R.setp(comp, "is_partitioned", False, quiet=True)
        R.setp(comp, "seed", 1000 + int(e["name"][-2:]) if e["name"][-2:].isdigit() else 1000)
        comp.generate(True)
        R.log("PCG forest generated for " + e["name"])


def forest_scatter(spruce, pine):
    """Fallback: pre-computed natural placement -> Hierarchical Instanced Static Meshes."""
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    lib = unreal.SubobjectDataBlueprintFunctionLibrary
    for e in MAN["landscapes"]:
        path = os.path.join(R.TERRAIN, "trees_%s.csv" % e["name"])
        if not os.path.exists(path):
            continue
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        for species, mesh in (("spruce", spruce), ("pine", pine)):
            if not mesh:
                continue
            a = R.spawn(unreal.Actor, "Forest_%s_%s" % (e["name"], species), folder="Ride/Forest")
            root = sds.k2_gather_subobject_data_for_instance(a)[0]
            handle, _ = sds.add_new_subobject(unreal.AddNewSubobjectParams(
                parent_handle=root, new_class=unreal.HierarchicalInstancedStaticMeshComponent, blueprint_context=None))
            comp = lib.get_object(lib.get_data(handle))
            comp.set_static_mesh(mesh)
            comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            xs = []
            for r in rows:
                if r["species"] != species:
                    continue
                x, y = float(r["x_cm"]), float(r["y_cm"])
                s = float(r["scale"])
                xs.append(unreal.Transform(location=V(x, y, float(r["z_cm"]) - 20),
                                           rotation=R.rotator(roll=float(r["tilt"]), yaw=float(r["yaw"])),
                                           scale=V(s, s, s)))
            for i in range(0, len(xs), 20000):
                comp.add_instances(xs[i:i + 20000], False, True)
            R.log("forest %s %s: %d trees" % (e["name"], species, len(xs)))


def build_forest():
    R.delete_actors_with_prefix("Forest_")
    spruce, pine = R.load(ASSETS.get("tree_spruce")), R.load(ASSETS.get("tree_pine"))
    if not (spruce or pine):
        R.warn("No spruce/pine meshes found - add Megascans conifers from Fab (see README) and run step 2 again")
        return
    method = CFG.get("terrain", {}).get("forest_method", "pcg")
    if method == "pcg":
        try:
            forest_with_pcg(spruce, pine)
            return
        except Exception as e:  # noqa: BLE001
            R.warn("PCG forest could not be built in this Unreal version (%s) - using the natural scatter" % e)
            R.delete_actors_with_prefix("Forest_")
    forest_scatter(spruce, pine)


# ---------------------------------------------------------------------------
# 6. Camera + sun sequences (one per stretch)
# ---------------------------------------------------------------------------
def _channels(section):
    try:
        chans = section.get_all_channels()
    except Exception:  # noqa: BLE001
        chans = section.get_channels_by_type(unreal.MovieSceneScriptingDoubleChannel)
    return {c.channel_name if hasattr(c, "channel_name") else c.get_name(): c for c in chans}


def _key_all(ch, values, step=1):
    LIN = unreal.MovieSceneKeyInterpolation.LINEAR
    DR = unreal.SequenceTimeUnit.DISPLAY_RATE
    for f in range(0, len(values), step):
        ch.add_key(unreal.FrameNumber(f), float(values[f]), 0.0, DR, LIN)
    if (len(values) - 1) % step:
        ch.add_key(unreal.FrameNumber(len(values) - 1), float(values[-1]), 0.0, DR, LIN)


def _find(chs, *names):
    for n in names:
        for k, c in chs.items():
            if str(k).replace(" ", "").lower() == n.lower():
                return c
    return None


def setup_camera(cam):
    c = cam.get_cine_camera_component()
    fb = c.get_editor_property("filmback")
    R.setp(fb, "sensor_width", 36.0)            # full-frame 16:9
    R.setp(fb, "sensor_height", 20.25)
    c.set_editor_property("filmback", fb)
    R.setp(c, "current_focal_length", 24.0)
    R.setp(c, "current_aperture", 8.0)
    fs = c.get_editor_property("focus_settings")
    R.setp(fs, "focus_method", unreal.CameraFocusMethod.MANUAL)
    R.setp(fs, "manual_focus_distance", 400.0)   # 24 mm at f/8: sharp from ~1.3 m to infinity
    R.setp(fs, "smooth_focus_changes", False, quiet=True)
    c.set_editor_property("focus_settings", fs)


def build_sequences(sun):
    fps = PLAN["fps"]
    bird = R.load(ASSETS.get("bird_skeletal"))
    for st in PLAN["stretches"]:
        name = "Stretch_%02d" % st["id"]
        path = R.SEQ + "/" + name
        if R.eal.does_asset_exist(path):
            R.eal.delete_asset(path)
        seq = R.asset_tools.create_asset(name, R.SEQ, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
        seq.set_display_rate(unreal.FrameRate(fps, 1))
        rows = list(csv.DictReader(open(os.path.join(R.PLAN, st["camera_csv"]), encoding="utf-8")))
        n = len(rows)
        seq.set_playback_start(0)
        seq.set_playback_end(n)
        col = lambda k: [float(r[k]) for r in rows]

        cam = R.spawn(unreal.CineCameraActor, "RideCam_%02d" % st["id"], folder="Ride/Cameras")
        setup_camera(cam)
        b = seq.add_possessable(cam)
        tr = b.add_track(unreal.MovieScene3DTransformTrack)
        sec = tr.add_section()
        sec.set_range(0, n)
        ch = _channels(sec)
        for key, vals in (("Location.X", col("x")), ("Location.Y", col("y")), ("Location.Z", col("z")),
                          ("Rotation.X", col("roll")), ("Rotation.Y", col("pitch")), ("Rotation.Z", col("yaw"))):
            c = _find(ch, key)
            if c is None:
                raise RuntimeError("Transform channel %s not found (got %s)" % (key, list(ch)))
            _key_all(c, vals)
        add_track = getattr(seq, "add_track", None) or seq.add_master_track
        cut = add_track(unreal.MovieSceneCameraCutTrack)
        cs = cut.add_section()
        cs.set_range(0, n)
        try:
            bid = unreal.MovieSceneSequenceExtensions.get_portable_binding_id(seq, seq, b)
        except Exception:  # noqa: BLE001
            bid = seq.get_binding_id(b)
        cs.set_camera_binding_id(bid)

        # sun moves from morning towards midday through the ride
        sb = seq.add_possessable(sun)
        st_tr = sb.add_track(unreal.MovieScene3DTransformTrack)
        ss = st_tr.add_section()
        ss.set_range(0, n)
        sch = _channels(ss)
        _key_all(_find(sch, "Rotation.Y"), col("sun_pitch"), step=fps)
        _key_all(_find(sch, "Rotation.Z"), col("sun_yaw"), step=fps)
        if bird:
            add_birds(seq, st, rows, bird)
        R.eal.save_loaded_asset(seq)
        R.log("sequence %s: %d frames (%.1f min)" % (name, n, n / fps / 60))


def add_birds(seq, st, rows, mesh):
    """A couple of birds gliding across the sky ahead now and then - high and small, never in your face."""
    fps = PLAN["fps"]
    n = len(rows)
    for k, f0 in enumerate(range(int(25 * fps), n - 15 * fps, int(110 * fps))):
        r = rows[f0]
        yaw = math.radians(float(r["yaw"]))
        fx, fy = math.cos(yaw), math.sin(yaw)
        cx, cy, cz = float(r["x"]) + fx * 22000, float(r["y"]) + fy * 22000, float(r["z"]) + 5500
        a = R.spawn(unreal.SkeletalMeshActor, "Bird_%02d_%02d" % (st["id"], k), folder="Ride/Birds")
        a.skeletal_mesh_component.set_skeletal_mesh_asset(mesh) if hasattr(
            a.skeletal_mesh_component, "set_skeletal_mesh_asset") else a.skeletal_mesh_component.set_skeletal_mesh(mesh)
        b = seq.add_possessable(a)
        t = b.add_track(unreal.MovieScene3DTransformTrack)
        s = t.add_section()
        s.set_range(f0, f0 + 14 * fps)
        ch = _channels(s)
        LIN = unreal.MovieSceneKeyInterpolation.LINEAR
        DR = unreal.SequenceTimeUnit.DISPLAY_RATE
        for i, f in enumerate((f0, f0 + 14 * fps)):
            side = -1 if i == 0 else 1
            _find(ch, "Location.X").add_key(unreal.FrameNumber(f), cx - fy * 9000 * side, 0.0, DR, LIN)
            _find(ch, "Location.Y").add_key(unreal.FrameNumber(f), cy + fx * 9000 * side, 0.0, DR, LIN)
            _find(ch, "Location.Z").add_key(unreal.FrameNumber(f), cz + 300 * i, 0.0, DR, LIN)
            _find(ch, "Rotation.Z").add_key(unreal.FrameNumber(f), math.degrees(yaw) + 90, 0.0, DR, LIN)


# ---------------------------------------------------------------------------
def main():
    R.levels.load_level(R.MAP)
    steps = [("Placing landscapes", place_landscapes), ("Sky and light", atmosphere),
             ("Road and guard rails", build_road), ("Lakes and rivers", build_water),
             ("Forest", build_forest)]
    sun = None
    problems = []
    for title, fn in steps:
        R.log("== " + title)
        try:
            res = fn()
            if title == "Sky and light":
                sun = res
        except Exception as e:  # noqa: BLE001
            problems.append("%s: %s" % (title, e))
            R.warn("%s failed: %s" % (title, e))
    R.log("== Camera sequences")
    try:
        build_sequences(sun or R.find_actor("Sun"))
    except Exception as e:  # noqa: BLE001
        problems.append("Camera sequences: %s" % e)
    R.levels.save_all_dirty_levels()
    R.eal.save_directory(R.GAME, only_if_is_dirty=True, recursive=True)
    msg = "Everything built. Close Unreal and press 'Render preview' on the control panel." if not problems \
        else "Built with problems:\n- " + "\n- ".join(problems) + "\n\nSee README > Troubleshooting."
    R.log(msg)
    unreal.EditorDialog.show_message("Rockies Ride - step 2", msg, unreal.AppMsgType.OK)


main()
