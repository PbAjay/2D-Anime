#!/usr/bin/env python3
"""
15-Second 2D/3D Hybrid Anime Cinematic Sample (v4.1 — Headless Cloud Safe)
360 frames @ 24 FPS | 2.39:1 Cinemascope | Works 100% headless on GitHub Actions!
  - Supports CYCLES_CPU (zero OpenGL crashes + OIDN denoising) and EEVEE
  - Stylized Anime Shading + Rim Light + Freestyle Colored Ink Outlines (#24191C)
  - Painterly Kuwahara Brush-Stroke Filter + Fog Glow + Horizontal Anamorphic Streaks
  - 9 Hollywood Camera Cuts (Macro Paw -> Telephoto Car -> OTS -> Overhead ->
    Driver Panic -> Wheel-Lock Slow-Mo -> 36-deg Drift -> Cat Leap -> Aftermath)
"""
import argparse
import math
import os
import random
import sys
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--out_dir", default="./render_out")
parser.add_argument("--engine", default="CYCLES_CPU", choices=["CYCLES_CPU", "EEVEE"])
parser.add_argument("--samples", type=int, default=12)
parser.add_argument("--preset", default="720p_scope", choices=["720p_scope", "1080p_scope"])
args = parser.parse_args(argv)
os.makedirs(args.out_dir, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. RENDER ENGINE + ANIME FREESTYLE INK OUTLINES
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
use_eevee = (args.engine == "EEVEE")

if use_eevee:
    scene.render.engine = (
        'BLENDER_EEVEE_NEXT'
        if 'BLENDER_EEVEE_NEXT' in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items
        else 'BLENDER_EEVEE'
    )
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = args.samples
else:
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.08
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.volume_bounces = 0

if args.preset == "1080p_scope":
    scene.render.resolution_x, scene.render.resolution_y = 1920, 804
else:
    scene.render.resolution_x, scene.render.resolution_y = 1280, 536

scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 360
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.ffmpeg.constant_rate_factor = 'HIGH'
scene.render.filepath = os.path.join(args.out_dir, "cat_anime_2d_raw.mp4")

# Enable Freestyle for crisp 2D anime ink outlines (#24191C)
scene.render.use_freestyle = True
scene.render.line_thickness = 1.35
view_layer = scene.view_layers[0]
view_layer.use_freestyle = True
fs = view_layer.freestyle_settings
if not fs.linesets:
    fs.linesets.new("AnimeInkLineSet")
ls = fs.linesets[0]
ls.select_silhouette = True
ls.select_crease = True
ls.select_border = True
if ls.linestyle is None:
    ls.linestyle = bpy.data.linestyles.new("AnimeInkStyle")
ls.linestyle.color = (0.14, 0.10, 0.12)
ls.linestyle.alpha = 0.85

scene.view_settings.view_transform = (
    'AgX' if 'AgX' in [i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items]
    else 'Filmic'
)

# ---------------------------------------------------------------------------
# 2. MONSOON TWILIGHT SKY
# ---------------------------------------------------------------------------
world = bpy.data.worlds.new("BeforeAgain_2D_Sky")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
w_out = wn.new("ShaderNodeOutputWorld")
bg = wn.new("ShaderNodeBackground")
bg.inputs["Color"].default_value = (0.07, 0.11, 0.17, 1.0)
bg.inputs["Strength"].default_value = 0.9
wl.new(bg.outputs["Background"], w_out.inputs["Surface"])

# ---------------------------------------------------------------------------
# 3. ANIME SHADERS (Works on BOTH EEVEE Next and Cycles CPU!)
# ---------------------------------------------------------------------------
def make_anime_mat(name, shadow_rgb, mid_rgb, lit_rgb, rim_rgb=(1.0, 0.82, 0.48), rim_strength=0.55):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n = mat.node_tree.nodes
    l = mat.node_tree.links
    n.clear()

    out = n.new("ShaderNodeOutputMaterial")
    if use_eevee:
        diff = n.new("ShaderNodeBsdfDiffuse")
        diff.inputs["Color"].default_value = (1, 1, 1, 1)
        s2rgb = n.new("ShaderNodeShaderToRGB")
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = 'CONSTANT'
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (*shadow_rgb, 1.0)
        ramp.color_ramp.elements[1].position = 0.28
        ramp.color_ramp.elements[1].color = (*mid_rgb, 1.0)
        e2 = ramp.color_ramp.elements.new(0.66)
        e2.color = (*lit_rgb, 1.0)

        lw = n.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.26
        rim_ramp = n.new("ShaderNodeValToRGB")
        rim_ramp.color_ramp.interpolation = 'CONSTANT'
        rim_ramp.color_ramp.elements[0].position = 0.72
        rim_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        rim_ramp.color_ramp.elements[1].position = 0.74
        rim_ramp.color_ramp.elements[1].color = (*rim_rgb, 1.0)

        mix_rim = n.new("ShaderNodeMix")
        mix_rim.data_type = 'RGBA'
        mix_rim.blend_type = 'ADD'
        mix_rim.inputs["Factor"].default_value = rim_strength

        em = n.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 1.0

        l.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])
        l.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
        l.new(lw.outputs["Facing"], rim_ramp.inputs["Fac"])
        l.new(ramp.outputs["Color"], mix_rim.inputs[6])
        l.new(rim_ramp.outputs["Color"], mix_rim.inputs[7])
        l.new(mix_rim.outputs[2], em.inputs["Color"])
        l.new(em.outputs["Emission"], out.inputs["Surface"])
    else:
        # Cycles-compatible stylized anime shader with crisp Fresnel rim light
        bsdf = n.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (*mid_rgb, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.55

        lw = n.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.26
        rim_ramp = n.new("ShaderNodeValToRGB")
        rim_ramp.color_ramp.interpolation = 'CONSTANT'
        rim_ramp.color_ramp.elements[0].position = 0.72
        rim_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        rim_ramp.color_ramp.elements[1].position = 0.75
        rim_ramp.color_ramp.elements[1].color = (*rim_rgb, 1.0)

        if "Emission Color" in bsdf.inputs:
            l.new(rim_ramp.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = rim_strength
        l.new(lw.outputs["Facing"], rim_ramp.inputs["Fac"])
        l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_wet_anime_road():
    mat = bpy.data.materials.new("WetAnimeAsphalt")
    mat.use_nodes = True
    n = mat.node_tree.nodes
    l = mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.04, 0.06, 0.09, 1.0)
    tc = n.new("ShaderNodeTexCoord")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 6.0
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[0].color = (0.03, 0.03, 0.03, 1.0)
    ramp.color_ramp.elements[1].position = 0.58
    ramp.color_ramp.elements[1].color = (0.42, 0.42, 0.42, 1.0)
    l.new(tc.outputs["Object"], noise.inputs["Vector"])
    l.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    l.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_emissive(name, rgb, strength=18.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n = mat.node_tree.nodes
    l = mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    em = n.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgb, 1.0)
    em.inputs["Strength"].default_value = strength
    l.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat

# ---------------------------------------------------------------------------
# 4. ENVIRONMENT (Wet Street, Lit Interiors, Flyover, Streetlamps, Rain)
# ---------------------------------------------------------------------------
road_mat = make_wet_anime_road()
bldg_mat = make_anime_mat("AnimeBuilding", (0.08, 0.11, 0.17), (0.16, 0.21, 0.28), (0.28, 0.33, 0.42), (0.95, 0.65, 0.32), 0.35)
warm_win = make_emissive("WarmWindow", (1.0, 0.72, 0.36), 6.0)
cool_win = make_emissive("CoolShop", (0.35, 0.84, 1.0), 5.0)
lane_mat = make_anime_mat("LaneDash", (0.35, 0.32, 0.20), (0.65, 0.60, 0.38), (0.85, 0.80, 0.55), rim_strength=0.1)

bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 32, 0))
road = bpy.context.active_object
road.scale = (11.0, 110.0, 1.0)
road.data.materials.append(road_mat)

for i in range(18):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, -6 + i * 5.2, 0.006))
    d = bpy.context.active_object
    d.scale = (0.18, 2.4, 1.0)
    d.data.materials.append(lane_mat)

for side in (-1, 1):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(side * 7.2, 32, 0.12))
    sw = bpy.context.active_object
    sw.scale = (3.4, 110.0, 0.24)
    sw.data.materials.append(bldg_mat)

    for i in range(8):
        by = -8 + i * 11.5
        bh = 10.0 + (i % 3) * 3.5
        bx = side * 11.5
        bpy.ops.mesh.primitive_cube_add(size=1, location=(bx, by, bh / 2.0))
        b = bpy.context.active_object
        b.scale = (5.2, 10.2, bh)
        b.data.materials.append(bldg_mat)

        bpy.ops.mesh.primitive_cube_add(size=1, location=(bx - side * 2.45, by, 1.6))
        shop = bpy.context.active_object
        shop.scale = (0.4, 7.5, 2.6)
        shop.data.materials.append(warm_win if i % 2 == 0 else cool_win)

        for fl in range(1, int(bh // 3.2)):
            for wy in (-2.5, 0.0, 2.5):
                if (i + fl + int(wy)) % 2 == 0:
                    bpy.ops.mesh.primitive_cube_add(size=1, location=(bx - side * 2.52, by + wy, 1.5 + fl * 3.0))
                    w = bpy.context.active_object
                    w.scale = (0.25, 1.4, 1.6)
                    w.data.materials.append(warm_win)

bpy.ops.mesh.primitive_cube_add(size=1, location=(-8.0, 35, 8.8))
deck = bpy.context.active_object
deck.scale = (9.0, 120.0, 1.5)
deck.data.materials.append(bldg_mat)

lamp_em = make_emissive("SodiumLamp", (1.0, 0.68, 0.25), 26.0)
for i in range(6):
    ly = -2 + i * 15.0
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=6.4, location=(side * 5.7, ly, 3.2))
        bpy.context.active_object.data.materials.append(bldg_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(side * 4.8, ly, 6.2))
        bpy.context.active_object.data.materials.append(lamp_em)

        ld = bpy.data.lights.new(f"Lamp_{side}_{i}", type='POINT')
        ld.energy = 1400
        ld.color = (1.0, 0.68, 0.28)
        lo = bpy.data.objects.new(f"Lamp_{side}_{i}", ld)
        lo.location = (side * 4.8, ly, 5.8)
        scene.collection.objects.link(lo)

# ---------------------------------------------------------------------------
# 5. SEAMLESS ANIME CAT
# ---------------------------------------------------------------------------
cat_cel = make_anime_mat("AnimeCatCel", (0.34, 0.16, 0.08), (0.76, 0.44, 0.18), (0.96, 0.68, 0.36), (1.0, 0.90, 0.62), 0.70)
eye_em = make_emissive("CatEyes", (1.0, 0.78, 0.22), 3.0)

mb_data = bpy.data.metaballs.new("CatMB")
mb_data.resolution = 0.05
mb_obj = bpy.data.objects.new("CatMB", mb_data)
scene.collection.objects.link(mb_obj)
for co, rad, sc in [
    ((0.0, 0.0, 0.28), 0.19, (1.5, 0.85, 0.9)),
    ((0.24, 0.0, 0.36), 0.13, (1.0, 0.9, 0.95)),
    ((0.36, 0.0, 0.44), 0.14, (1.0, 0.95, 0.9)),
    ((-0.24, 0.0, 0.30), 0.14, (1.0, 0.85, 0.95)),
    ((0.18, 0.08, 0.13), 0.065, (0.7, 0.7, 2.2)),
    ((0.18, -0.08, 0.13), 0.065, (0.7, 0.7, 2.2)),
    ((-0.20, 0.08, 0.13), 0.07, (0.75, 0.7, 2.2)),
    ((-0.20, -0.08, 0.13), 0.07, (0.75, 0.7, 2.2)),
    ((-0.38, 0.0, 0.42), 0.045, (0.8, 0.8, 2.6)),
]:
    el = mb_data.elements.new(type='ELLIPSOID')
    el.co, el.radius = co, rad
    el.size_x, el.size_y, el.size_z = sc[0] * rad, sc[1] * rad, sc[2] * rad

bpy.context.view_layer.objects.active = mb_obj
mb_obj.select_set(True)
bpy.ops.object.convert(target='MESH')
cat_mesh = bpy.context.active_object
bpy.ops.object.shade_smooth()
cat_mesh.data.materials.append(cat_cel)

cat_root = bpy.data.objects.new("Cat_Root", None)
scene.collection.objects.link(cat_root)
cat_mesh.parent = cat_root

for sy in (-0.07, 0.07):
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.055, depth=0.11, location=(0.35, sy, 0.56))
    e = bpy.context.active_object
    e.data.materials.append(cat_cel)
    e.parent = cat_root
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.024, location=(0.47, sy * 0.72, 0.46))
    ey = bpy.context.active_object
    ey.data.materials.append(eye_em)
    ey.parent = cat_root

for f, loc, rot in [
    (1,   (-3.0, 3.0, 0.0), (0, 0, 0.0)),
    (45,  (-2.0, 3.0, 0.0), (0, 0, 0.0)),
    (130, (-0.3, 3.0, 0.0), (0, 0, 0.15)),
    (150, (-0.1, 3.0, 0.0), (0, 0, 1.35)),
    (265, (-0.1, 3.0, 0.0), (0, 0, 1.45)),
    (295, (1.4,  2.6, 0.65), (0, -0.25, 0.1)),
    (320, (3.2,  2.2, 0.0), (0, 0.08, -0.1)),
    (360, (6.2,  1.2, 0.0), (0, 0, -0.2)),
]:
    cat_root.location, cat_root.rotation_euler = loc, rot
    cat_root.keyframe_insert("location", frame=f)
    cat_root.keyframe_insert("rotation_euler", frame=f)

# ---------------------------------------------------------------------------
# 6. ANIME CAR + DRIVER + LOCKING WHEELS + DRIFT
# ---------------------------------------------------------------------------
car_cel = make_anime_mat("AnimeCarCel", (0.12, 0.02, 0.03), (0.42, 0.04, 0.06), (0.78, 0.12, 0.14), (1.0, 0.90, 0.75), 0.65)
tire_cel = make_anime_mat("TireCel", (0.02, 0.02, 0.03), (0.05, 0.06, 0.07), (0.12, 0.13, 0.15), rim_strength=0.2)
skin_cel = make_anime_mat("DriverSkin", (0.45, 0.28, 0.20), (0.76, 0.56, 0.44), (0.95, 0.78, 0.66), (0.4, 0.8, 1.0), 0.45)
hl_em = make_emissive("Headlight", (1.0, 0.94, 0.80), 45.0)
brake_em = make_emissive("BrakeLight", (1.0, 0.05, 0.05), 30.0)
dash_em = make_emissive("DashGlow", (0.25, 0.78, 1.0), 5.0)

car_root = bpy.data.objects.new("Car_Root", None)
scene.collection.objects.link(car_root)
car_pivot = bpy.data.objects.new("Car_Pivot", None)
scene.collection.objects.link(car_pivot)
car_pivot.parent = car_root

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.65))
body = bpy.context.active_object
body.scale = (1.95, 4.5, 0.68)
body.modifiers.new("Sub", 'SUBSURF').levels = 2
bpy.ops.object.shade_smooth()
body.data.materials.append(car_cel)
body.parent = car_pivot

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.35, 1.32))
roof = bpy.context.active_object
roof.scale = (1.65, 2.0, 0.08)
roof.data.materials.append(car_cel)
roof.parent = car_pivot

bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.85, 0.86))
dash = bpy.context.active_object
dash.scale = (1.55, 0.45, 0.25)
dash.data.materials.append(dash_em)
dash.parent = car_pivot

driver_target = bpy.data.objects.new("DriverTarget", None)
scene.collection.objects.link(driver_target)
driver_target.location = (0.38, -0.20, 1.12)
driver_target.parent = car_pivot

bpy.ops.mesh.primitive_uv_sphere_add(radius=0.13, location=(0.38, -0.18, 1.12))
dh = bpy.context.active_object
bpy.ops.object.shade_smooth()
dh.data.materials.append(skin_cel)
dh.parent = car_pivot

wheels = []
for idx, (wx, wy, wz) in enumerate([(-0.96, -1.42, 0.36), (0.96, -1.42, 0.36), (-0.96, 1.42, 0.36), (0.96, 1.42, 0.36)]):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.36, depth=0.28, location=(wx, wy, wz))
    w = bpy.context.active_object
    w.rotation_euler = (0, math.radians(90), 0)
    w.data.materials.append(tire_cel)
    w.parent = car_root
    wheels.append(w)

for sx in (-0.68, 0.68):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, location=(sx, -2.22, 0.68))
    hl = bpy.context.active_object
    hl.data.materials.append(hl_em)
    hl.parent = car_pivot

    sd = bpy.data.lights.new(f"HL_{sx}", type='SPOT')
    sd.energy = 24000
    sd.spot_size = math.radians(50)
    sd.color = (1.0, 0.92, 0.76)
    so = bpy.data.objects.new(f"HL_{sx}", sd)
    so.location = (sx, -2.28, 0.68)
    so.rotation_euler = (math.radians(87), 0, 0)
    so.parent = car_pivot
    scene.collection.objects.link(so)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(sx, 2.24, 0.72))
    bl = bpy.context.active_object
    bl.scale = (0.38, 0.08, 0.14)
    bl.data.materials.append(brake_em)
    bl.parent = car_pivot

for f, loc, yaw in [
    (1,   (0.2, 72.0, 0.0), 0.0),
    (84,  (0.2, 46.0, 0.0), 0.0),
    (168, (0.2, 22.0, 0.0), 0.0),
    (205, (0.2, 13.5, 0.0), 0.0),
    (252, (0.0,  8.8, 0.0), math.radians(16)),
    (300, (-0.5, 5.4, 0.0), math.radians(36)),
    (335, (-0.8, 4.6, 0.0), math.radians(38)),
    (360, (-0.8, 4.6, 0.0), math.radians(38)),
]:
    car_root.location, car_root.rotation_euler = loc, (0, 0, yaw)
    car_root.keyframe_insert("location", frame=f)
    car_root.keyframe_insert("rotation_euler", frame=f)

for f, rot in [
    (1, (0, 0, 0)), (204, (0, 0, 0)),
    (216, (math.radians(-4.8), math.radians(2.0), 0)),
    (275, (math.radians(-3.5), math.radians(6.5), 0)),
    (350, (0, 0, 0)),
]:
    car_pivot.rotation_euler = rot
    car_pivot.keyframe_insert("rotation_euler", frame=f)

for w in wheels:
    w.rotation_euler = (0, math.radians(90), 0)
    w.keyframe_insert("rotation_euler", frame=1)
    w.rotation_euler = (math.radians(-4200), math.radians(90), 0)
    w.keyframe_insert("rotation_euler", frame=205)
    w.keyframe_insert("rotation_euler", frame=360)

grip_mat = make_emissive("WetGripMark", (0.02, 0.03, 0.05), 0.5)
for name, x0, x1 in [("GripL", -0.75, -1.4), ("GripR", 1.15, 0.4)]:
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, 9.0, 0.01))
    s = bpy.context.active_object
    s.name = name
    s.data.materials.append(grip_mat)
    s.scale = (0.28, 0.001, 1.0)
    s.keyframe_insert("scale", frame=204)
    s.scale = (0.28, 8.8, 1.0)
    s.keyframe_insert("scale", frame=260)

rain_em = make_emissive("RainStreak", (0.75, 0.88, 1.0), 1.8)
rng = random.Random(42)
bpy.ops.mesh.primitive_cylinder_add(vertices=4, radius=0.005, depth=0.6)
r_base = bpy.context.active_object
r_base.data.materials.append(rain_em)
r_mesh = r_base.data
bpy.data.objects.remove(r_base)
for i in range(220):
    ro = bpy.data.objects.new(f"Rain_{i}", r_mesh)
    scene.collection.objects.link(ro)
    x, y, z0 = rng.uniform(-10, 10), rng.uniform(-4, 55), rng.uniform(1, 12)
    ro.rotation_euler = (math.radians(8), math.radians(-10), 0)
    ro.location = (x, y, z0)
    ro.keyframe_insert("location", frame=1)
    ro.location = (x - 1.2, y - 0.8, z0 - 22.0)
    ro.keyframe_insert("location", frame=360)

# ---------------------------------------------------------------------------
# 7. 9 HOLLYWOOD CAMERA CUTS
# ---------------------------------------------------------------------------
def make_cam(name, loc, target, lens=50.0, fstop=2.2):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.focus_object = target
    cd.dof.aperture_fstop = fstop
    co = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(co)
    co.location = loc
    tr = co.constraints.new('TRACK_TO')
    tr.target = target
    tr.track_axis = 'TRACK_NEGATIVE_Z'
    tr.up_axis = 'UP_Y'
    return co

c1 = make_cam("C1_MacroPaw",       (-2.2, 2.0, 0.18), cat_root,      90,  1.8)
c2 = make_cam("C2_TelephotoCar",   (-1.4, 6.0, 0.45), car_root,      115, 2.8)
c3 = make_cam("C3_OTS_BehindCat",  (-1.8, 1.5, 0.34), car_root,      38,  3.2)
c4 = make_cam("C4_OverheadCat",    (-0.2, 2.8, 5.80), cat_root,      32,  2.8)
c5 = make_cam("C5_DriverPanic",    ( 0.6, -2.6, 1.15), driver_target, 75, 2.0)
c5.parent = car_pivot
c6 = make_cam("C6_WheelLockMacro", (-2.6, 1.5, 0.35), wheels[2],     85,  2.0)
c6.parent = car_root
c7 = make_cam("C7_DriftAction",    ( 3.8, 2.2, 0.72), car_root,      26,  2.8)
c8 = make_cam("C8_CatEscape",      ( 1.2, 0.2, 0.55), cat_root,      40,  2.2)
c9 = make_cam("C9_Aftermath",      (-2.2, 1.5, 1.10), car_root,      50,  2.4)

scene.camera = c1
for frame, cam, lbl in [
    (1, c1, "01_MacroPaw"), (44, c2, "02_Telephoto"), (85, c3, "03_OTS"),
    (133, c4, "04_Overhead"), (169, c5, "05_Driver"), (205, c6, "06_WheelLock"),
    (253, c7, "07_Drift"), (301, c8, "08_Escape"), (337, c9, "09_Aftermath"),
]:
    m = scene.timeline_markers.new(lbl, frame=frame)
    m.camera = cam

# ---------------------------------------------------------------------------
# 8. COMPOSITOR: PAINTERLY KUWAHARA + FOG GLOW + ANAMORPHIC STREAKS
# ---------------------------------------------------------------------------
scene.use_nodes = True
cn = scene.node_tree.nodes
cl = scene.node_tree.links
cn.clear()
rl = cn.new("CompositorNodeRLayers")

try:
    kuw = cn.new("CompositorNodeKuwahara")
    kuw.variation = 'ANISOTROPIC'
    kuw.size = 3
    prev = kuw
    cl.new(rl.outputs["Image"], kuw.inputs["Image"])
except Exception:
    prev = rl

g_fog = cn.new("CompositorNodeGlare")
g_fog.glare_type = 'FOG_GLOW'
g_fog.threshold = 1.0
g_fog.size = 8

g_streak = cn.new("CompositorNodeGlare")
g_streak.glare_type = 'STREAKS'
g_streak.streaks = 2
g_streak.angle_offset = 0.0
g_streak.threshold = 2.4
g_streak.fade = 0.90

comp = cn.new("CompositorNodeComposite")
cl.new(prev.outputs["Image"], g_fog.inputs["Image"])
cl.new(g_fog.outputs["Image"], g_streak.inputs["Image"])
cl.new(g_streak.outputs["Image"], comp.inputs["Image"])

bpy.ops.render.render(animation=True)
print("Rendered 15s 2D-Anime video ->", scene.render.filepath)
