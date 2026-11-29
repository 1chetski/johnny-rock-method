"""STEP 1 - run inside the Unreal Editor:  Tools > Execute Python Script... > step1_setup.py

* finds your Fab / Megascans assets and writes rockies-ride/assets.json
* imports the terrain mask textures
* builds the landscape, road and guard-rail materials
* creates the level /Game/Ride/Maps/Icefields

Then import the landscapes using build/terrain/LANDSCAPE_IMPORT_CHECKLIST.md
(the control panel shows the same table) and run step2_build.py.
"""
import glob
import os

import unreal

import ride_ue as R

WHITE = "/Engine/EngineResources/WhiteSquareTexture"
FLAT_NORMAL = "/Engine/EngineMaterials/FlatNormal"
FALLBACK_COLOR = {
    "surface_meadow": (0.16, 0.20, 0.08), "surface_forest_floor": (0.11, 0.09, 0.06),
    "surface_rock": (0.30, 0.29, 0.27), "surface_scree": (0.36, 0.34, 0.31),
    "surface_gravel": (0.34, 0.32, 0.29), "surface_snow": (0.86, 0.88, 0.92),
    "surface_glacier": (0.60, 0.74, 0.82), "surface_asphalt": (0.07, 0.07, 0.075),
}


# ---------------------------------------------------------------------------
def import_textures():
    R.ensure_dir(R.TEX)
    tasks = []
    for path in sorted(glob.glob(os.path.join(R.TERRAIN, "*_mask_*.png"))):
        t = unreal.AssetImportTask()
        t.filename = path
        t.destination_path = R.TEX
        t.automated = True
        t.replace_existing = True
        t.save = True
        tasks.append(t)
    R.asset_tools.import_asset_tasks(tasks)
    for t in tasks:
        for p in t.imported_object_paths:
            tex = unreal.load_asset(p)
            R.setp(tex, "srgb", False)
            R.setp(tex, "compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            R.setp(tex, "mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP, quiet=True)
            R.setp(tex, "address_x", unreal.TextureAddress.TA_CLAMP)
            R.setp(tex, "address_y", unreal.TextureAddress.TA_CLAMP)
            R.eal.save_loaded_asset(tex)
    R.log("imported %d mask textures" % len(tasks))


# ---------------------------------------------------------------------------
class Graph:
    """Tiny helper to build material node graphs from Python."""

    def __init__(self, path, name):
        full = path + "/" + name
        if R.eal.does_asset_exist(full):
            R.eal.delete_asset(full)
        self.m = R.asset_tools.create_asset(name, path, unreal.Material, unreal.MaterialFactoryNew())
        self.row = 0

    def node(self, cls, col=-1600, **props):
        e = R.mel.create_material_expression(self.m, cls, col, self.row * 140 - 2000)
        self.row += 1
        for k, v in props.items():
            R.setp(e, k, v)
        return e

    def link(self, a, a_out, b, b_in):
        if not R.mel.connect_material_expressions(a, a_out, b, b_in):
            R.warn("could not link %s.%s -> %s.%s" % (a.get_name(), a_out, b.get_name(), b_in))

    def out(self, e, e_out, prop):
        R.mel.connect_material_property(e, e_out, prop)

    def scalar(self, name, value):
        return self.node(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=value)

    def color(self, name, rgb):
        return self.node(unreal.MaterialExpressionVectorParameter, parameter_name=name,
                         default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1))

    def op(self, cls, a, a_out, b, b_out="", **props):
        e = self.node(cls, col=-900, **props)
        self.link(a, a_out, e, "A")
        if isinstance(b, (int, float)):
            R.setp(e, "const_b", float(b))
        else:
            self.link(b, b_out, e, "B")
        return e

    def lerp(self, a, a_out, b, b_out, alpha, alpha_out):
        e = self.node(unreal.MaterialExpressionLinearInterpolate, col=-500)
        self.link(a, a_out, e, "A")
        self.link(b, b_out, e, "B")
        self.link(alpha, alpha_out, e, "Alpha")
        return e

    def mask(self, src, src_out, r=False, g=False, b=False, a=False):
        e = self.node(unreal.MaterialExpressionComponentMask, col=-1100, r=r, g=g, b=b, a=a)
        self.link(src, src_out, e, "")
        return e

    def tex(self, name, texture, uv, uv_out, kind="color", shared="wrap"):
        tex = texture or unreal.load_asset(WHITE if kind != "normal" else FLAT_NORMAL)
        st = sampler_for(tex, kind)
        e = self.node(unreal.MaterialExpressionTextureSampleParameter2D, col=-1300, parameter_name=name,
                      texture=tex, sampler_type=st)
        R.setp(e, "sampler_source", unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS if shared == "wrap"
               else unreal.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS)
        if uv is not None:
            self.link(uv, uv_out, e, "UVs")
        return e

    def finish(self):
        R.mel.layout_material_expressions(self.m)
        R.mel.recompile_material(self.m)
        R.eal.save_loaded_asset(self.m)
        return self.m


def sampler_for(tex, kind):
    T = unreal.MaterialSamplerType
    try:
        cs = tex.get_editor_property("compression_settings")
        srgb = tex.get_editor_property("srgb")
    except Exception:  # noqa: BLE001
        cs, srgb = None, kind == "color"
    if cs == unreal.TextureCompressionSettings.TC_NORMALMAP:
        return T.SAMPLERTYPE_NORMAL
    if cs == unreal.TextureCompressionSettings.TC_MASKS:
        return T.SAMPLERTYPE_MASKS
    if cs == unreal.TextureCompressionSettings.TC_GRAYSCALE:
        return T.SAMPLERTYPE_GRAYSCALE if not srgb else T.SAMPLERTYPE_COLOR
    return T.SAMPLERTYPE_COLOR if srgb else T.SAMPLERTYPE_LINEAR_COLOR


def surface(g, slot, assets, world_xy):
    """Albedo / normal / roughness / AO for one Megascans surface, world-aligned."""
    a = assets.get(slot) or {}
    tile_cm = float(a.get("tile_m", 4.0)) * 100
    uv = g.op(unreal.MaterialExpressionDivide, world_xy, "", tile_cm)
    name = slot.replace("surface_", "").title().replace("_", "")
    alb_t, nrm_t, ord_t = R.load(a.get("albedo")), R.load(a.get("normal")), R.load(a.get("ord"))
    if alb_t:
        alb = g.tex(name + "_Albedo", alb_t, uv, "")
        # break up tiling with a second, larger, rotated sample of the same texture
        uv2 = g.op(unreal.MaterialExpressionMultiply, uv, "", 0.137)
        alb2 = g.tex(name + "_AlbedoMacro", alb_t, uv2, "")
        macro = g.node(unreal.MaterialExpressionNoise, scale=0.0004, quality=1, levels=4, output_min=0.0, output_max=1.0)
        g.link(world_xy, "", macro, "Position")
        alb_rgb = g.lerp(alb, "RGB", alb2, "RGB", macro, "")
        alb_out = (alb_rgb, "")
    else:
        c = g.color(name + "_Color", FALLBACK_COLOR.get(slot, (0.3, 0.3, 0.3)))
        alb_out = (c, "")
    nrm_out = (g.tex(name + "_Normal", nrm_t, uv, "", kind="normal"), "RGB") if nrm_t else None
    if ord_t:
        o = g.tex(name + "_ORD", ord_t, uv, "", kind="masks")
        rough_out, ao_out = (o, "G"), (o, "R")
    else:
        rough_out = (g.scalar(name + "_Roughness", 0.9 if slot != "surface_glacier" else 0.35), "")
        ao_out = (g.scalar(name + "_AO", 1.0), "")
    return {"albedo": alb_out, "normal": nrm_out, "rough": rough_out, "ao": ao_out}


def build_landscape_material(assets):
    g = Graph(R.MAT, "M_RideLandscape")
    wp = g.node(unreal.MaterialExpressionWorldPosition)
    world_xy = g.mask(wp, "", r=True, g=True)
    origin = g.node(unreal.MaterialExpressionVectorParameter, parameter_name="MaskOrigin",
                    default_value=unreal.LinearColor(0, 0, 0, 0))
    origin_xy = g.mask(origin, "", r=True, g=True)
    size = g.scalar("MaskSize", 806400.0)
    rel = g.op(unreal.MaterialExpressionSubtract, world_xy, "", origin_xy, "")
    muv = g.op(unreal.MaterialExpressionDivide, rel, "", size, "")
    mask_a = g.tex("MaskA", None, muv, "", kind="masks", shared="clamp")
    mask_b = g.tex("MaskB", None, muv, "", kind="masks", shared="clamp")

    order = [  # (surface, mask texture, channel) - later entries paint over earlier ones
        ("surface_meadow", None, None),
        ("surface_forest_floor", mask_a, "R"),
        ("surface_scree", mask_b, "R"),
        ("surface_gravel", mask_b, "B"),
        ("surface_rock", mask_a, "A"),
        ("surface_snow", mask_a, "G"),
        ("surface_glacier", mask_a, "B"),
    ]
    acc = None
    for slot, mtex, ch in order:
        s = surface(g, slot, assets, world_xy)
        if acc is None:
            acc = dict(s)
            if acc["normal"] is None:
                flat = g.node(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(0, 0, 1, 0))
                acc["normal"] = (flat, "")
            continue
        for key in ("albedo", "rough", "ao", "normal"):
            src = s[key]
            if src is None:
                continue
            l = g.lerp(acc[key][0], acc[key][1], src[0], src[1], mtex, ch)
            acc[key] = (l, "")
    P = unreal.MaterialProperty
    g.out(acc["albedo"][0], acc["albedo"][1], P.MP_BASE_COLOR)
    g.out(acc["rough"][0], acc["rough"][1], P.MP_ROUGHNESS)
    g.out(acc["ao"][0], acc["ao"][1], P.MP_AMBIENT_OCCLUSION)
    g.out(acc["normal"][0], acc["normal"][1], P.MP_NORMAL)

    # alpine grass & flowers via Landscape Grass, only where the meadow mask says so
    grass = make_grass_type(assets)
    if grass:
        go = g.node(unreal.MaterialExpressionLandscapeGrassOutput, col=-300)
        try:
            go.set_editor_property("grass_types", [unreal.GrassInput(name="Meadow", grass_type=grass)])
            inv_forest = g.node(unreal.MaterialExpressionOneMinus)
            g.link(mask_a, "R", inv_forest, "")
            gw = g.op(unreal.MaterialExpressionMultiply, mask_b, "G", inv_forest, "")
            g.link(gw, "", go, "Meadow")
        except Exception as e:  # noqa: BLE001
            R.warn("grass output not connected: %s" % e)
    return g.finish()


def make_grass_type(assets):
    mesh = R.load(assets.get("grass_mesh"))
    if not mesh:
        R.warn("No grass mesh found - alpine grass will be missing (add a Megascans grass from Fab)")
        return None
    path = R.MAT + "/LGT_AlpineMeadow"
    if R.eal.does_asset_exist(path):
        return unreal.load_asset(path)
    factory = R.first_attr(unreal, "LandscapeGrassTypeFactory")
    try:
        gt = R.asset_tools.create_asset("LGT_AlpineMeadow", R.MAT, unreal.LandscapeGrassType, factory() if factory else None)
    except Exception as e:  # noqa: BLE001
        R.warn("Could not create the Landscape Grass Type automatically (%s). See README > Troubleshooting." % e)
        return None
    varieties = []
    for m, dens in ((mesh, 18.0), (R.load(assets.get("flower_mesh")), 1.2)):
        if not m:
            continue
        v = unreal.GrassVariety()
        R.setp(v, "grass_mesh", m)
        R.setp(v, "grass_density", unreal.PerPlatformFloat(default=dens), quiet=True) or R.setp(v, "grass_density", dens)
        R.setp(v, "use_grid", False)
        R.setp(v, "random_rotation", True)
        R.setp(v, "align_to_surface", True)
        R.setp(v, "scaling", unreal.GrassScaling.UNIFORM)
        R.setp(v, "scale_x", unreal.FloatInterval(0.7, 1.4))
        R.setp(v, "start_cull_distance", unreal.PerPlatformInt(default=9000), quiet=True)
        R.setp(v, "end_cull_distance", unreal.PerPlatformInt(default=12000), quiet=True)
        varieties.append(v)
    R.setp(gt, "grass_varieties", varieties)
    R.eal.save_loaded_asset(gt)
    return gt


def build_road_material(assets):
    g = Graph(R.MAT, "M_RideRoad")
    uv = g.node(unreal.MaterialExpressionTextureCoordinate)
    swap = g.scalar("UVSwap", 0.0)
    cust = g.node(unreal.MaterialExpressionCustom, col=-1100)
    R.setp(cust, "output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    R.setp(cust, "inputs", [unreal.CustomInput(input_name="UV"), unreal.CustomInput(input_name="Swap")])
    R.setp(cust, "code", (
        "float along = lerp(UV.x, UV.y, Swap);\n"
        "float across = lerp(UV.y, UV.x, Swap);\n"
        "float W = 1050.0;                     // road + shoulders, cm\n"
        "float x = abs((across - 0.5) * W);\n"
        "float centre = step(x, 5.0) * step(frac(along), 0.3333);   // 3 m dash, 6 m gap\n"
        "float edge = step(360.0, x) * step(x, 375.0);              // white edge line\n"
        "float shoulder = smoothstep(380.0, 395.0, x);              // gravel shoulder\n"
        "return float3(centre, edge, shoulder);"))
    g.link(uv, "", cust, "UV")
    g.link(swap, "", cust, "Swap")
    wp = g.node(unreal.MaterialExpressionWorldPosition)
    world_xy = g.mask(wp, "", r=True, g=True)
    asphalt = surface(g, "surface_asphalt", assets, world_xy)
    gravel = surface(g, "surface_gravel", assets, world_xy)
    c_mask = g.mask(cust, "", r=True)
    e_mask = g.mask(cust, "", g=True)
    s_mask = g.mask(cust, "", b=True)
    base = g.lerp(asphalt["albedo"][0], asphalt["albedo"][1], gravel["albedo"][0], gravel["albedo"][1], s_mask, "")
    yellow = g.color("LineYellow", (0.50, 0.36, 0.02))
    white = g.color("LineWhite", (0.70, 0.70, 0.68))
    wear = g.node(unreal.MaterialExpressionNoise, scale=0.02, levels=3, output_min=0.55, output_max=1.0)
    g.link(world_xy, "", wear, "Position")
    c_w = g.op(unreal.MaterialExpressionMultiply, c_mask, "", wear, "")
    e_w = g.op(unreal.MaterialExpressionMultiply, e_mask, "", wear, "")
    base = g.lerp(base, "", yellow, "", c_w, "")
    base = g.lerp(base, "", white, "", e_w, "")
    rough = g.lerp(asphalt["rough"][0], asphalt["rough"][1], gravel["rough"][0], gravel["rough"][1], s_mask, "")
    P = unreal.MaterialProperty
    g.out(base, "", P.MP_BASE_COLOR)
    g.out(rough, "", P.MP_ROUGHNESS)
    if asphalt["normal"]:
        g.out(asphalt["normal"][0], asphalt["normal"][1], P.MP_NORMAL)
    return g.finish()


def build_rail_material():
    g = Graph(R.MAT, "M_RideGuardRail")
    c = g.color("Steel", (0.56, 0.57, 0.58))
    n = g.node(unreal.MaterialExpressionNoise, scale=0.05, levels=3, output_min=0.35, output_max=0.6)
    wp = g.node(unreal.MaterialExpressionWorldPosition)
    g.link(wp, "", n, "Position")
    m = g.scalar("Metallic", 0.9)
    P = unreal.MaterialProperty
    g.out(c, "", P.MP_BASE_COLOR)
    g.out(m, "", P.MP_METALLIC)
    g.out(n, "", P.MP_ROUGHNESS)
    return g.finish()


def landscape_instances(parent):
    man = R.load_json(os.path.join(R.TERRAIN, "terrain_manifest.json"))
    for e in man["landscapes"]:
        name = "MI_Landscape_" + e["name"]
        full = R.MAT + "/" + name
        mi = unreal.load_asset(full) if R.eal.does_asset_exist(full) else R.asset_tools.create_asset(
            name, R.MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        R.mel.set_material_instance_parent(mi, parent)
        R.mel.set_material_instance_vector_parameter_value(
            mi, "MaskOrigin", unreal.LinearColor(e["corner_cm"][0], e["corner_cm"][1], 0, 0))
        R.mel.set_material_instance_scalar_parameter_value(mi, "MaskSize", e["size_m"] * 100)
        for p, f in (("MaskA", e["mask_a"]), ("MaskB", e["mask_b"])):
            tex = R.load(R.TEX + "/" + os.path.splitext(f)[0])
            if tex:
                R.mel.set_material_instance_texture_parameter_value(mi, p, tex)
        R.eal.save_loaded_asset(mi)


def create_level():
    R.ensure_dir(R.GAME + "/Maps")
    if R.eal.does_asset_exist(R.MAP):
        R.levels.load_level(R.MAP)
        return
    try:
        R.levels.new_level(R.MAP, False)          # UE 5.3+: (path, is_partitioned_world)
    except TypeError:
        R.levels.new_level(R.MAP)
    R.levels.save_current_level()


def main():
    for d in (R.MAT, R.TEX, R.SEQ, R.MESH, R.PCG):
        R.ensure_dir(d)
    assets = R.discover_assets()
    import_textures()
    land = build_landscape_material(assets)
    landscape_instances(land)
    build_road_material(assets)
    build_rail_material()
    create_level()
    R.log("STEP 1 DONE. Now import the landscapes: open rockies-ride/build/terrain/LANDSCAPE_IMPORT_CHECKLIST.md, "
          "then run step2_build.py")
    unreal.EditorDialog.show_message(
        "Rockies Ride - step 1 done",
        "Next: import the landscapes listed in\nrockies-ride/build/terrain/LANDSCAPE_IMPORT_CHECKLIST.md\n"
        "(also shown on the control panel), then run step2_build.py.",
        unreal.AppMsgType.OK)


main()
