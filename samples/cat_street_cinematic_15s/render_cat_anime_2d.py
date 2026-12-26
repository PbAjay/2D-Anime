#!/usr/bin/env python3
"""
15-Second 2D/3D Hybrid Anime Cinematic Pipeline (v6.0 — Real .GLB Asset Loader + Fixed Framing)
  - Automatically imports real 3D models from ./assets/ if present:
      assets/cat.glb, assets/car.glb, assets/driver.glb
  - Normalizes scale/pivot and applies anime rim-lighting + Freestyle ink outlines (#24191C)
  - Fixes v5 bugs: solid cat mesh (no disappearing metaball), crisp focus on all 9 cameras,
    balanced headlight bloom (no whiteout), and 10x parallel chunk rendering.
"""
import argparse
import math
import os
import random
import sys
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--out_dir", default="./chunk_out")
parser.add_argument("--assets_dir", default="./assets")
parser.add_argument("--start_frame", type=int, default=1)
parser.add_argument("--end_frame", type=int, default=360)
parser.add_argument("--frame_step", type=int, default=2)
parser.add_argument("--samples", type=int, default=8)
parser.add_argument("--preset", default="720p_scope", choices=["720p_scope", "1080p_scope"])
args = parser.parse_args(argv)
os.makedirs(args.out_dir, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. CYCLES CPU + FREESTYLE ANIME INK OUTLINES
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = args.samples
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.08
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 2
scene.cycles.diffuse_bounces = 1
scene.cycles.glossy_bounces = 1
scene.cycles.transmission_bounces = 0
scene.cycles.volume_bounces = 0
scene.render.threads_mode = 'AUTO'

if args.preset == "1080p_scope":
    scene.render.resolution_x, scene.render.resolution_y = 1920, 804
else:
    scene.render.resolution_x, scene.render.resolution_y = 1280, 536

scene.render.fps = 24
scene.frame_start = args.start_frame
scene.frame_end = args.end_frame
scene.frame_step = args.frame_step
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.compression = 15
scene.render.use_file_extension = True
scene.render.filepath = os.path.join(args.out_dir, "frame_")

scene.render.use_freestyle = True
scene.render.line_thickness = 1.4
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
ls.linestyle.alpha = 0.90

scene.view_settings.view_transform = (
    'AgX' if 'AgX' in [i.identifier for i in scene.view_settings.bl_rna.properties['view_transform'].enum_items]
    else 'Filmic'
)

# ---------------------------------------------------------------------------
# 2. MONSOON TWILIGHT SKY
# ---------------------------------------------------------------------------
world = bpy.data.worlds.new("BeforeAgain_Sky")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
w_out = wn.new("ShaderNodeOutputWorld")
bg = wn.new("ShaderNodeBackground")
bg.inputs["Color"].default_value = (0.05, 0.08, 0.14, 1.0)
bg.inputs["Strength"].default_value = 0.85
wl.new(bg.outputs["Background"], w_out.inputs["Surface"])

# ---------------------------------------------------------------------------
# 3. MATERIALS & REAL .GLB IMPORTER
# ---------------------------------------------------------------------------
def make_anime_mat(name, mid_rgb, rim_rgb=(1.0, 0.82, 0.48), rim_strength=0.45, roughness=0.55):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n = mat.node_tree.nodes
    l = mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*mid_rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness

    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    rim_ramp = n.new("ShaderNodeValToRGB")
    rim_ramp.color_ramp.interpolation = 'CONSTANT'
    rim_ramp.color_ramp.elements[0].position = 0.74
    rim_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    rim_ramp.color_ramp.elements[1].position = 0.77
    rim_ramp.color_ramp.elements[1].color = (*rim_rgb, 1.0)

    if "Emission Color" in bsdf.inputs:
        l.new(rim_ramp.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = rim_strength
    l.new(lw.outputs["Facing"], rim_ramp.inputs["Fac"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_emissive(name, rgb, strength=12.0):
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


def make_wet_road():
    mat = bpy.data.materials.new("WetAsphalt")
    mat.use_nodes = True
    n = mat.node_tree.nodes
    l = mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.03, 0.045, 0.07, 1.0)
    tc = n.new("ShaderNodeTexCoord")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 6.0
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1.0)
    ramp.color_ramp.elements[1].position = 0.58
    ramp.color_ramp.elements[1].color = (0.45, 0.45, 0.45, 1.0)
    l.new(tc.outputs["Object"], noise.inputs["Vector"])
    l.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    l.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    l.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def import_glb_normalized(filepath, parent_obj, target_max_dim, z_offset=0.0):
    if not os.path.exists(filepath):
        return False
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=filepath)
    imported = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in imported if o.type == 'MESH']
    if not meshes:
        return False

    bpy.context.view_layer.update()
    xs, ys, zs = [], [], []
    for m in meshes:
        for corner in m.bound_box:
            w = m.matrix_world @ Vector(corner)
            xs.append(w.x); ys.append(w.y); zs.append(w.z)
    size = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1e-4)
    scale = target_max_dim / size
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    min_z = min(zs)

    holder = bpy.data.objects.new(os.path.basename(filepath) + "_Holder", None)
    scene.collection.objects.link(holder)
    for o in imported:
        if o.parent is None:
            o.parent = holder
    holder.scale = (scale, scale, scale)
    holder.location = (-cx * scale, -cy * scale, -min_z * scale + z_offset)
    holder.parent = parent_obj
    print(f"Loaded real 3D model: {filepath} (scale={scale:.3f})")
    return True

# ---------------------------------------------------------------------------
# 4. ENVIRONMENT (Wet Indian Street + Warm/Cool Shopfronts + Streetlamps)
# ---------------------------------------------------------------------------
road_mat = make_wet_road()
bldg_mat = make_anime_mat("Building", (0.12, 0.16, 0.23), (0.95, 0.65, 0.32), 0.25)
warm_win = make_emissive("WarmWindow", (1.0, 0.72, 0.36), 4.5)
cool_win = make_emissive("CoolShop", (0.35, 0.84, 1.0), 4.0)
lane_mat = make_anime_mat("LaneDash", (0.72, 0.66, 0.40), rim_strength=0.05)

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

lamp_em = make_emissive("SodiumLamp", (1.0, 0.68, 0.25), 14.0)
for i in range(6):
    ly = -2 + i * 15.0
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.08, depth=6.4, location=(side * 5.7, ly, 3.2))
        bpy.context.active_object.data.materials.append(bldg_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(side * 4.8, ly, 6.2))
        bpy.context.active_object.data.materials.append(lamp_em)

        ld = bpy.data.lights.new(f"Lamp_{side}_{i}", type='POINT')
        ld.energy = 1100
        ld.color = (1.0, 0.68, 0.28)
        lo = bpy.data.objects.new(f"Lamp_{side}_{i}", ld)
        lo.location = (side * 4.8, ly, 5.8)
        scene.collection.objects.link(lo)

# ---------------------------------------------------------------------------
# 5. CAT (Loads assets/cat.glb if present, else solid sculpted mesh)
# ---------------------------------------------------------------------------
cat_root = bpy.data.objects.new("Cat_Root", None)
scene.collection.objects.link(cat_root)

cat_loaded = import_glb_normalized(os.path.join(args.assets_dir, "cat.glb"), cat_root, target_max_dim=0.85)
if not cat_loaded:
    cat_mat = make_anime_mat("CatFur", (0.78, 0.44, 0.16), (1.0, 0.88, 0.58), 0.55)
    eye_em = make_emissive("CatEyes", (1.0, 0.82, 0.22), 2.5)
    parts = [
        ("CatTorso", (0.0, 0.0, 0.30), (0.34, 0.15, 0.16)),
        ("CatHead",  (0.36, 0.0, 0.46), (0.14, 0.13, 0.13)),
        ("CatLegFL", (0.18, 0.08, 0.14), (0.045, 0.045, 0.15)),
        ("CatLegFR", (0.18, -0.08, 0.14), (0.045, 0.045, 0.15)),
        ("CatLegBL", (-0.20, 0.08, 0.14), (0.05, 0.045, 0.15)),
        ("CatLegBR", (-0.20, -0.08, 0.14), (0.05, 0.045, 0.15)),
        ("CatTail",  (-0.38, 0.0, 0.42), (0.035, 0.035, 0.20)),
    ]
    for pname, loc, sc in parts:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=1.0, location=loc)
        p = bpy.context.active_object
        p.name = pname
        p.scale = sc
        bpy.ops.object.shade_smooth()
        p.data.materials.append(cat_mat)
        p.parent = cat_root
    for sy in (-0.07, 0.07):
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.05, depth=0.11, location=(0.35, sy, 0.60))
        e = bpy.context.active_object
        e.data.materials.append(cat_mat)
        e.parent = cat_root
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.022, location=(0.48, sy * 0.72, 0.48))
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
# 6. CAR + DRIVER (Loads assets/car.glb & assets/driver.glb if present)
# ---------------------------------------------------------------------------
car_root = bpy.data.objects.new("Car_Root", None)
scene.collection.objects.link(car_root)
car_pivot = bpy.data.objects.new("Car_Pivot", None)
scene.collection.objects.link(car_pivot)
car_pivot.parent = car_root

driver_target = bpy.data.objects.new("DriverTarget", None)
scene.collection.objects.link(driver_target)
driver_target.location = (0.38, -0.20, 1.12)
driver_target.parent = car_pivot

car_loaded = import_glb_normalized(os.path.join(args.assets_dir, "car.glb"), car_pivot, target_max_dim=4.5)
driver_loaded = import_glb_normalized(os.path.join(args.assets_dir, "driver.glb"), car_pivot, target_max_dim=1.2, z_offset=0.55)

wheels = []
if not car_loaded:
    car_mat = make_anime_mat("CarPaint", (0.55, 0.05, 0.07), (1.0, 0.85, 0.70), 0.45, roughness=0.25)
    tire_mat = make_anime_mat("Tire", (0.04, 0.04, 0.05), rim_strength=0.15)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.65))
    body = bpy.context.active_object
    body.scale = (1.95, 4.5, 0.68)
    body.modifiers.new("Sub", 'SUBSURF').levels = 2
    bpy.ops.object.shade_smooth()
    body.data.materials.append(car_mat)
    body.parent = car_pivot

    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.35, 1.25))
    cabin = bpy.context.active_object
    cabin.scale = (1.65, 2.1, 0.55)
    cabin.data.materials.append(car_mat)
    cabin.parent = car_pivot

    for wx, wy, wz in [(-0.96, -1.42, 0.36), (0.96, -1.42, 0.36), (-0.96, 1.42, 0.36), (0.96, 1.42, 0.36)]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.36, depth=0.28, location=(wx, wy, wz))
        w = bpy.context.active_object
        w.rotation_euler = (0, math.radians(90), 0)
        w.data.materials.append(tire_mat)
        w.parent = car_root
        wheels.append(w)

# Headlight Spotlights (balanced intensity—no whiteout)
hl_em = make_emissive("Headlight", (1.0, 0.94, 0.80), 12.0)
for sx in (-0.68, 0.68):
    if not car_loaded:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=(sx, -2.22, 0.68))
        hl = bpy.context.active_object
        hl.data.materials.append(hl_em)
        hl.parent = car_pivot
    sd = bpy.data.lights.new(f"HL_{sx}", type='SPOT')
    sd.energy = 8500
    sd.spot_size = math.radians(48)
    sd.color = (1.0, 0.92, 0.76)
    so = bpy.data.objects.new(f"HL_{sx}", sd)
    so.location = (sx, -2.28, 0.68)
    so.rotation_euler = (math.radians(87), 0, 0)
    so.parent = car_pivot
    scene.collection.objects.link(so)

for f, loc, yaw in [
    (1,   (0.2, 68.0, 0.0), 0.0),
    (84,  (0.2, 44.0, 0.0), 0.0),
    (168, (0.2, 20.0, 0.0), 0.0),
    (205, (0.2, 13.0, 0.0), 0.0),
    (252, (0.0,  8.5, 0.0), math.radians(16)),
    (300, (-0.5, 5.4, 0.0), math.radians(36)),
    (335, (-0.8, 4.6, 0.0), math.radians(38)),
    (360, (-0.8, 4.6, 0.0), math.radians(38)),
]:
    car_root.location, car_root.rotation_euler = loc, (0, 0, yaw)
    car_root.keyframe_insert("location", frame=f)
    car_root.keyframe_insert("rotation_euler", frame=f)

for f, rot in [
    (1, (0, 0, 0)), (204, (0, 0, 0)),
    (216, (math.radians(-4.5), math.radians(2.0), 0)),
    (275, (math.radians(-3.2), math.radians(6.0), 0)),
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

# ---------------------------------------------------------------------------
# 7. 9 FRAMED HOLLYWOOD CAMERA CUTS (Sharp Focus — No Blurry Wall!)
# ---------------------------------------------------------------------------
def make_cam(name, loc, target, lens=50.0, fstop=5.6):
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

wheel_target = wheels[2] if wheels else car_root
c1 = make_cam("C1_CatEstablish",   (-1.2, 1.4, 0.42), cat_root,      50, 5.6)
c2 = make_cam("C2_TelephotoCar",   (-1.8, 5.0, 0.65), car_root,      95, 5.6)
c3 = make_cam("C3_OTS_BehindCat",  (-1.8, 1.2, 0.48), car_root,      38, 5.6)
c4 = make_cam("C4_OverheadCat",    (-0.2, 2.8, 5.20), cat_root,      32, 5.6)
c5 = make_cam("C5_CarFrontLow",    (-2.2, -4.5, 0.95), car_root,     50, 5.6)
c5.parent = car_pivot
c6 = make_cam("C6_WheelLockMacro", (-2.4, 1.6, 0.40), wheel_target,  65, 5.6)
c6.parent = car_root
c7 = make_cam("C7_DriftAction",    ( 4.2, 1.8, 0.85), car_root,      28, 5.6)
c8 = make_cam("C8_CatEscape",      ( 1.2, 0.2, 0.55), cat_root,      40, 5.6)
c9 = make_cam("C9_Aftermath",      (-2.8, 0.8, 1.20), car_root,      45, 5.6)

cuts = [
    (1, c1, "01_CatEstablish"), (44, c2, "02_Telephoto"), (85, c3, "03_OTS"),
    (133, c4, "04_Overhead"), (169, c5, "05_CarFront"), (205, c6, "06_WheelLock"),
    (253, c7, "07_Drift"), (301, c8, "08_Escape"), (337, c9, "09_Aftermath"),
]
active_cam = c1
for frame, cam, lbl in cuts:
    m = scene.timeline_markers.new(lbl, frame=frame)
    m.camera = cam
    if frame <= args.start_frame:
        active_cam = cam
scene.camera = active_cam

# ---------------------------------------------------------------------------
# 8. COMPOSITOR: PAINTERLY KUWAHARA + BALANCED FOG GLOW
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
g_fog.threshold = 1.6
g_fog.size = 7

comp = cn.new("CompositorNodeComposite")
cl.new(prev.outputs["Image"], g_fog.inputs["Image"])
cl.new(g_fog.outputs["Image"], comp.inputs["Image"])

bpy.ops.render.render(animation=True)
print(f"Rendered frames {args.start_frame}..{args.end_frame} -> {args.out_dir}")
