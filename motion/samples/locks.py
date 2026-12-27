"""Blender sample, run inside Blender through the MCP connector: a wall of padlocks, and one gives way."""

import math
import os

import bpy

ROOT = os.environ.get("STUDIO_ROOT", "")  # or write the full path of the project folder here
if not ROOT:
    raise ValueError("Set ROOT to the project folder")
OUT = os.path.join(ROOT, "data/samples/work/blender/f_")
bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene


def material(name, color, metal=0.0, rough=0.35, glow=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Emission Color"].default_value = (*color, 1)
    b.inputs["Emission Strength"].default_value = glow
    return m


def shape(obj, mat, parent=None):
    obj.data.materials.append(mat)
    obj.parent = parent
    return obj


gold, steel = material("gold", (1.0, 0.55, 0.08), 0.6, 0.3), material("steel", (0.75, 0.8, 0.9), 0.9, 0.2)
dark, wall = material("dark", (0.01, 0.01, 0.02)), material("wall", (0.035, 0.05, 0.16), 0, 0.6)
ink = material("ink", (0.004, 0.005, 0.02), 0, 0.9)
bad, white = material("bad", (1.0, 0.55, 0.08), 0.3, 0.3), material("white", (1, 1, 1), 0, 0.5, 1.2)
b = next(n for n in bad.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
for frame, color, glow in ((48, (1, 0.55, 0.08, 1), 0), (54, (0.9, 0.005, 0.01, 1), 0.25)):
    for key, value in (("Base Color", color), ("Emission Color", color), ("Emission Strength", glow)):
        b.inputs[key].default_value = value
        b.inputs[key].keyframe_insert("default_value", frame=frame)


def lock(x, z, broken=False):
    root = bpy.data.objects.new("lock", None)
    scene.collection.objects.link(root)
    root.location = (x, 0, z)
    bpy.ops.mesh.primitive_cube_add(size=1)
    body = shape(bpy.context.view_layer.objects.active, bad if broken else gold, root)
    body.scale = (1.3, 0.5, 1.05)
    bevel = body.modifiers.new("bevel", "BEVEL")
    bevel.width, bevel.segments = 0.12, 5
    curve = bpy.data.curves.new("shackle", "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", 0.09, 5
    line = curve.splines.new("POLY")
    arc = [(0.38 * math.cos(math.pi * i / 16), 0.95 + 0.38 * math.sin(math.pi * i / 16)) for i in range(17)]
    points = [(0.38, 0.4), *arc, (-0.38, 0.4)]
    line.points.add(len(points) - 1)
    for p, (px, pz) in zip(line.points, points, strict=True):
        p.co = (px, 0, pz, 1)
    shackle = bpy.data.objects.new("shackle", curve)
    scene.collection.objects.link(shackle)
    shape(shackle, steel, root)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=0.1, location=(0, -0.25, 0.08), rotation=(math.pi / 2, 0, 0))
    shape(bpy.context.view_layer.objects.active, dark, root)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.25, -0.13))
    slot = shape(bpy.context.view_layer.objects.active, dark, root)
    slot.scale = (0.1, 0.1, 0.32)
    return root, shackle


for row in range(-4, 5):
    for col in range(-2, 3):
        broken = row == 0 and col == 0
        root, shackle = lock(col * 1.75, row * 2.0, broken)
        if not broken:
            continue
        for frame, turn in ((36, 0), (39, 0.12), (42, -0.12), (45, 0.12), (48, 0), (56, 0.16), (120, 0.1)):
            root.rotation_euler[1] = turn
            root.keyframe_insert("rotation_euler", index=1, frame=frame)
        for frame, y in ((44, 0), (56, -1.1), (120, -1.4)):
            root.location.y = y
            root.keyframe_insert("location", index=1, frame=frame)
        for frame, lift, swing in ((48, 0, 0), (54, 0.38, 0), (62, 0.38, 0.9)):
            shackle.location.z, shackle.rotation_euler[2] = lift, swing
            shackle.keyframe_insert("location", index=2, frame=frame)
            shackle.keyframe_insert("rotation_euler", index=2, frame=frame)

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0.45, 0), rotation=(math.pi / 2, 0, 0))
shape(bpy.context.view_layer.objects.active, wall)

bpy.ops.object.camera_add(location=(0, -17, 0), rotation=(math.pi / 2, 0, 0))
camera = scene.camera = bpy.context.view_layer.objects.active
camera.data.lens = 50
for frame, y, x in ((1, -9, 1.2), (34, -17, 0), (48, -17, 0), (62, -13.5, 0), (120, -12.8, 0)):
    camera.location = (x, y, 0.7 if frame >= 34 else 0)
    camera.keyframe_insert("location", frame=frame)


def words(text, z, start, end):
    font = bpy.data.curves.new(text, "FONT")
    font.body, font.align_x, font.align_y, font.size, font.extrude = text, "CENTER", "CENTER", 0.62, 0.02
    font.font = bpy.data.fonts.load("/System/Library/Fonts/Supplemental/Arial Black.ttf")
    obj = bpy.data.objects.new(text, font)
    scene.collection.objects.link(obj)
    shape(obj, white, camera)
    obj.location = (0, z, -9)
    bpy.ops.mesh.primitive_cube_add(size=1)
    plate = shape(bpy.context.view_layer.objects.active, ink, obj)
    plate.location, plate.scale = (0, 0, -0.08), (len(text) * 0.46 + 0.5, 1.05, 0.06)
    for frame, size in ((start - 1, 0), (start + 5, 1.1), (start + 8, 1), (end - 1, 1), (end, 0)):
        obj.scale = (size * 0.7,) * 3
        obj.keyframe_insert("scale", frame=frame)
    return obj


words("Every door locked.", 2.35, 8, 50)
words("It takes one.", 2.35, 56, 200)

for name, at, power, size, color in (
    ("key", (-5, -9, 7), 1500, 5, (1, 0.93, 0.85)),
    ("rim", (6, -6, -5), 900, 6, (0.35, 0.5, 1)),
):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.size, light.color = power, size, color
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = at
    aim = obj.constraints.new("TRACK_TO")
    aim.target, aim.track_axis, aim.up_axis = bpy.data.objects["lock"], "TRACK_NEGATIVE_Z", "UP_Y"

world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
back = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
back.inputs[0].default_value, back.inputs[1].default_value = (0.2, 0.28, 0.6, 1), 0.35

r = scene.render
engines = [e.identifier for e in r.bl_rna.properties["engine"].enum_items]
r.engine = next(e for e in engines if "EEVEE" in e)
r.resolution_x, r.resolution_y, r.resolution_percentage, r.fps = 1080, 1920, 100, 30
r.image_settings.file_format, r.filepath = "PNG", OUT
scene.view_settings.view_transform = "Standard"
scene.eevee.taa_render_samples = 32
scene.frame_start, scene.frame_end = 1, 120
print("scene ready", r.engine, len(scene.objects))
