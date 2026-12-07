"""3D-Version vom Test-Reel ("every lie makes it rain") mit Blender (bpy, Cycles CPU).

Ablauf: Timeline + Ton aus test_video.build_timeline() -> 3D-Welt bauen ->
jeden Frame rendern (PNG, überspringt fertige) -> Untertitel drauf -> mp4.

Aufruf:
  python3 tools/render3d.py OUT.mp4 [--frames DIR] [--preview N] [--only SZENE]
"""
import argparse, json, math, os, random, subprocess, sys, time
import bpy
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import test_video as tv  # Skript, Stimme, Musik, Untertitel

FPS = 24
RX, RY = 720, 1280
TEX = os.path.join(os.path.dirname(__file__), "..", "assets", "tex")
os.makedirs(TEX, exist_ok=True)
rnd = random.Random(3)
PI = math.pi

# =================================================================== Helfer
def srgb(c):
    """0-255 sRGB -> linear 0-1"""
    def f(x):
        x /= 255
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)

MATS = {}
def mat(col, rough=0.55, emit=0.0, name=None, alpha_img=None):
    key = name or (col, rough, emit)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new(str(key))
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(col)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = srgb(col)
        b.inputs["Emission Strength"].default_value = emit
    if alpha_img:
        img = bpy.data.images.load(alpha_img)
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    MATS[key] = m
    return m

def img_mat(path, name, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(path)
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.8
    if emit:
        nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    return m

def box(dims, loc, col, parent=None, bevel=0.0, rough=0.55, emit=0.0, pivot_top=False, name="box"):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object; o.name = name
    if pivot_top:                         # Ursprung oben (Arme/Beine schwingen)
        for v in o.data.vertices:
            v.co.z -= 0.5
    o.scale = dims
    o.data.materials.append(mat(col, rough, emit) if isinstance(col, tuple) else col)
    if bevel:
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = 3
    if parent:
        o.parent = parent
    o.location = loc
    return o

def mesh(verts, faces, col, loc=(0, 0, 0), parent=None, name="mesh"):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.data.materials.append(mat(col) if isinstance(col, tuple) else col)
    o.location = loc
    if parent:
        o.parent = parent
    return o

def prism(w, d, h, col, loc):
    """Dach: Dreiecks-Prisma, Grundfläche w x d, Höhe h."""
    x, y = w / 2, d / 2
    v = [(-x, -y, 0), (x, -y, 0), (0, -y, h), (-x, y, 0), (x, y, 0), (0, y, h)]
    f = [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (0, 2, 5, 3)]
    return mesh(v, f, col, loc, name="roof")

def empty(loc=(0, 0, 0), name="e", parent=None):
    o = bpy.data.objects.new(name, None); bpy.context.collection.objects.link(o)
    if parent:
        o.parent = parent
    o.location = loc
    return o

def sphere(r, loc, col, parent=None, sub=2, smooth=True, emit=0.0):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=r)
    o = bpy.context.object
    if smooth:
        bpy.ops.object.shade_smooth()
    o.data.materials.append(mat(col, 0.7, emit) if isinstance(col, tuple) else col)
    if parent:
        o.parent = parent
    o.location = loc
    return o

def cyl(r, depth, loc, col, verts=12, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth)
    o = bpy.context.object
    o.data.materials.append(mat(col) if isinstance(col, tuple) else col)
    if parent:
        o.parent = parent
    o.location = loc; o.rotation_euler = rot
    return o

def plane(w, h, loc, m, parent=None, rot=(PI / 2, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1)
    o = bpy.context.object
    o.scale = (w, h, 1)
    o.data.materials.append(m)
    if parent:
        o.parent = parent
    o.location = loc; o.rotation_euler = rot
    return o

# =================================================================== Texturen (PIL)
FONT = tv.FONT

def face_png(expr):
    p = os.path.join(TEX, f"face_{expr}.png")
    S = 512
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    k = (30, 30, 30, 255)
    ey, er = 200, 34
    if expr == "shock":
        er = 46
    for ex in (170, 342):
        d.ellipse([ex - er, ey - er * 1.35, ex + er, ey + er * 1.35], fill=k)
        d.ellipse([ex - er * 0.35 + 8, ey - er * 0.9, ex + er * 0.25 + 8, ey - er * 0.2], fill=(255, 255, 255, 255))
    my = 330
    if expr == "smile":
        d.arc([150, my - 90, 362, my + 40], 25, 155, fill=k, width=22)
    elif expr == "big":
        d.chord([140, my - 80, 372, my + 90], 0, 180, fill=(40, 20, 20, 255))
        d.chord([185, my + 20, 327, my + 88], 180, 360, fill=(220, 70, 80, 255))
    elif expr == "frown":
        d.arc([170, my - 10, 342, my + 110], 205, 335, fill=k, width=22)
    elif expr == "shock":
        d.ellipse([210, my - 30, 302, my + 80], fill=(40, 20, 20, 255))
    elif expr in ("nervous", "crumbs"):
        pts = [(150 + i * 30, my + (14 if i % 2 else -10)) for i in range(8)]
        d.line(pts, fill=k, width=18, joint="curve")
        if expr == "crumbs":
            for x, y in [(130, 300), (380, 285), (300, 420), (200, 410), (395, 390), (120, 380)]:
                d.ellipse([x - 13, y - 11, x + 13, y + 11], fill=(140, 85, 40, 255))
    elif expr == "angry":
        d.line([100, 110, 215, 150], fill=k, width=24)
        d.line([412, 110, 297, 150], fill=k, width=24)
        d.line([195, my + 30, 317, my + 30], fill=k, width=22)
    im.save(p)
    return p

def text_png(name, w, h, bg, lines, size, col=(255, 255, 255)):
    p = os.path.join(TEX, f"{name}.png")
    im = Image.new("RGBA", (w, h), bg); d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, size)
    total = len(lines) * size * 1.25
    y = (h - total) / 2
    for ln, c in lines:
        bb = d.textbbox((0, 0), ln, font=f)
        d.text(((w - (bb[2] - bb[0])) / 2 - bb[0], y), ln, font=f, fill=c or col)
        y += size * 1.25
    im.save(p)
    return p

# =================================================================== Figuren
SKIN = (255, 204, 150)
FACE_MATS = {}

class Char:
    def __init__(self, loc, rot_z, shirt, pants, hair=None, hat=None, glasses=False, umbrella=None,
                 scale=1.0, face="smile"):
        self.root = empty(loc, "char")
        self.root.rotation_euler = (0, 0, rot_z)
        self.root.scale = (scale,) * 3
        self.base = Vector(loc)
        r = self.root
        self.legs = [box((0.48, 0.5, 1.05), (x, 0, 1.05), pants, r, 0.04, pivot_top=True) for x in (-0.26, 0.26)]
        self.torso = box((1.05, 0.55, 1.05), (0, 0, 1.58), shirt, r, 0.06)
        self.arms = [box((0.44, 0.48, 1.0), (x, 0, 2.08), shirt, r, 0.04, pivot_top=True) for x in (-0.76, 0.76)]
        for a in self.arms:   # Hände
            box((0.42, 0.46, 0.25), (0, 0, -1.1), SKIN, a, 0.04).scale = (0.42, 0.46, 0.25)
        self.head = box((0.95, 0.9, 0.9), (0, 0, 2.62), SKIN, r, 0.12)
        self.face = plane(0.84, 0.84, (0, -0.456, 2.6), FACE_MATS[face], r)
        if hair:
            box((1.0, 0.95, 0.3), (0, 0.02, 3.03), hair, r, 0.08)
            box((1.0, 0.25, 0.55), (0, 0.38, 2.82), hair, r, 0.06)
            if hair == (120, 70, 40):   # Mama: Dutt
                sphere(0.3, (0, 0.25, 3.25), hair, r)
        if hat == "cap":
            box((1.02, 0.97, 0.32), (0, 0.0, 3.08), (40, 110, 230), r, 0.1)
            box((0.9, 0.5, 0.07), (0, -0.62, 2.96), (30, 85, 190), r, 0.03)
        if hat == "top":
            cyl(0.75, 0.06, (0, 0, 3.1), (25, 25, 30), 24, r)
            cyl(0.48, 0.8, (0, 0, 3.5), (25, 25, 30), 24, r)
            cyl(0.49, 0.14, (0, 0, 3.2), (200, 30, 40), 24, r)
        if glasses:
            for x in (-0.2, 0.2):
                bpy.ops.mesh.primitive_torus_add(major_radius=0.15, minor_radius=0.025)
                g = bpy.context.object; g.data.materials.append(mat((20, 20, 20)))
                g.parent = r; g.location = (x, -0.48, 2.7); g.rotation_euler = (PI / 2, 0, 0)
        self.umb = None
        if umbrella:
            self.umb = empty((-0.45, 0, 0), "umb", self.arms[1])
            cyl(0.04, 2.3, (0, 0, 0.4), (60, 60, 60), 8, self.umb)
            bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=1.5, depth=0.7)
            c = bpy.context.object; c.data.materials.append(mat(umbrella, 0.4))
            c.parent = self.umb; c.location = (0, 0, 1.75)
            self.arms[1].rotation_euler = (0, -0.0, 0)
        self.sweat = None

    def set_face(self, expr):
        self.face.data.materials[0] = FACE_MATS[expr]

    def anim(self, T, walk=0.0, talk=False, arms_up=False, seed=0):
        """Idle-Wippen, Laufen, Arme."""
        ph = T * 7 + seed
        self.root.location = self.base + Vector((0, 0, abs(math.sin(T * 3 + seed)) * 0.05))
        sw = math.sin(ph) * 0.6 * walk
        self.legs[0].rotation_euler.x = sw
        self.legs[1].rotation_euler.x = -sw
        if arms_up:
            for i, a in enumerate(self.arms):
                a.rotation_euler = (0, (2.6 + 0.15 * math.sin(T * 8)) * (1 if i else -1), 0)
        else:
            self.arms[0].rotation_euler = (-sw * 0.8 + 0.05 * math.sin(T * 2 + seed), 0, 0)
            if not self.umb:
                self.arms[1].rotation_euler = (sw * 0.8 + 0.05 * math.sin(T * 2.3 + seed), 0, 0)
            else:
                self.arms[1].rotation_euler = (0.25, 0, 0.0)
        self.head.rotation_euler = (0, 0.05 * math.sin(T * 1.7 + seed), 0.08 * math.sin(T * 1.1 + seed))
        self.face.rotation_euler = (PI / 2, 0.05 * math.sin(T * 1.7 + seed), 0.08 * math.sin(T * 1.1 + seed))

    def world_head(self):
        return self.root.matrix_world @ Vector((0, 0, 2.62))

# =================================================================== Wolken, Regen, Blitz
class RainCloud:
    def __init__(self, n=34, col=(150, 155, 172)):
        self.root = empty((0, 0, -100), "cloud")
        self.m = mat(col, 0.9, name=f"cloud{col}")
        self.puffs = [sphere(r, (x, y, z), self.m, self.root) for x, y, z, r in
                      [(-0.9, 0, 0, 0.7), (-0.2, 0.1, 0.3, 0.95), (0.7, 0, 0.15, 0.8), (1.3, 0.1, -0.1, 0.55),
                       (0.1, -0.2, -0.2, 0.75), (-1.4, 0.05, -0.15, 0.5)]]
        dm = mat((140, 190, 255), 0.2, 1.5, name="drop")
        self.drops = [box((0.035, 0.035, 0.42), (0, 0, -100), dm, name="drop") for _ in range(n)]
        self.off = [(rnd.uniform(-1.3, 1.3), rnd.uniform(-0.6, 0.6), rnd.random()) for _ in range(n)]

    def place(self, pos, T, s=1.0, fall=3.2, on=True, heavy=1.0):
        if not on:
            self.root.location = (0, 0, -100)
            for d in self.drops:
                d.location = (0, 0, -100)
            return
        self.root.location = pos
        self.root.scale = (s, s, s)
        act = int(len(self.drops) * min(1, heavy))
        for i, (d, (ox, oy, ph)) in enumerate(zip(self.drops, self.off)):
            if i >= act:
                d.location = (0, 0, -100); continue
            k = (T * 2.2 * (1 + ph * 0.3) + ph) % 1.0
            d.location = (pos[0] + ox * s, pos[1] + oy * s, pos[2] - 0.4 * s - k * fall * s)
            d.scale = (0.035 * s ** 0.3, 0.035 * s ** 0.3, 0.42 * s ** 0.5)

def bolt(seed, start, length):
    r = random.Random(seed)
    cu = bpy.data.curves.new("bolt", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.12
    sp = cu.splines.new("POLY")
    pts = [Vector(start)]
    while start[2] - pts[-1].z < length:
        p = pts[-1] + Vector((r.uniform(-1.6, 1.6), r.uniform(-0.5, 0.5), -r.uniform(1.4, 2.6)))
        pts.append(p)
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1)
    o = bpy.data.objects.new("bolt", cu); bpy.context.collection.objects.link(o)
    o.data.materials.append(mat((255, 250, 200), 0.1, 40, name="boltm"))
    o.hide_render = True
    return o

# =================================================================== Welt
def setup_render(samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transparent_max_bounces = 4
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = RX, RY
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.render.film_transparent = False

class World:
    def __init__(self):
        w = bpy.data.worlds.new("w"); bpy.context.scene.world = w
        w.use_nodes = True
        nt = w.node_tree
        bg = nt.nodes["Background"]
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        nt.links.new(tc.outputs["Window"], sep.inputs[0])
        nt.links.new(sep.outputs["Y"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
        self.ramp, self.bg = ramp.color_ramp, bg
        bpy.ops.object.light_add(type="SUN")
        self.sun = bpy.context.object
        self.sun.rotation_euler = (0.75, 0.25, 0.55)
        self.sun.data.angle = 0.12
        self.fill = None

    def set(self, low, high, strength, sun, sun_col=(255, 245, 225)):
        self.ramp.elements[0].color = srgb(low)
        self.ramp.elements[1].color = srgb(high)
        self.bg.inputs["Strength"].default_value = strength
        self.sun.data.energy = sun
        self.sun.data.color = srgb(sun_col)[:3]

def lerp(a, b, k):
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(len(a)))

DAY = dict(low=(170, 215, 255), high=(70, 140, 250), strength=1.0, sun=4.0)
GLOOMY = dict(low=(160, 170, 190), high=(110, 125, 150), strength=0.8, sun=1.6)
DUSK = dict(low=(110, 90, 130), high=(40, 40, 80), strength=0.45, sun=0.5, sun_col=(255, 190, 160))
STORM = dict(low=(70, 70, 95), high=(25, 25, 45), strength=0.35, sun=0.25, sun_col=(190, 200, 255))

def mix_env(a, b, k):
    return dict(low=lerp(a["low"], b["low"], k), high=lerp(a["high"], b["high"], k),
                strength=a["strength"] + (b["strength"] - a["strength"]) * k,
                sun=a["sun"] + (b["sun"] - a["sun"]) * k,
                sun_col=lerp(a.get("sun_col", (255, 245, 225)), b.get("sun_col", (255, 245, 225)), k))

def build_town():
    box((400, 400, 0.1), (0, 0, -0.05), (110, 190, 95), rough=0.9)                       # Gras
    box((200, 7, 0.06), (0, 7, 0.0), (75, 75, 85), rough=0.8)                            # Straße
    for x in range(-100, 100, 6):
        box((2.5, 0.22, 0.02), (x, 7, 0.04), (245, 245, 245))
    box((200, 4, 0.2), (0, 1.5, 0.05), (205, 205, 210), rough=0.8)                       # Gehweg
    box((200, 4, 0.2), (0, 12.5, 0.05), (205, 205, 210), rough=0.8)
    cols = [(235, 120, 110), (130, 175, 235), (250, 210, 120), (175, 135, 215), (130, 210, 170), (245, 160, 90)]
    roofs = [(95, 70, 80), (70, 70, 95), (130, 60, 50)]
    win = mat((255, 240, 190), 0.3, 0.6, name="win")
    for i, x in enumerate(range(-60, 61, 9)):
        if 52 <= x <= 88:
            continue
        hy = -6.5
        h = rnd.choice([4.5, 5.2, 6.0])
        c = cols[i % len(cols)]
        box((7, 6, h), (x, hy, h / 2), c, rough=0.7)
        prism(7.6, 6.6, 2.8, roofs[i % 3], (x, hy, h))
        box((1.3, 0.2, 2.2), (x, hy + 3.05, 1.1), (120, 80, 50))
        for wx in (-2.2, 2.2):
            box((1.3, 0.15, 1.3), (x + wx, hy + 3.05, h - 1.6), win)
            box((1.6, 0.1, 1.6), (x + wx, hy + 3.0, h - 1.6), (255, 255, 255))
        # Baum zwischen Häusern
        tx = x + 4.5
        cyl(0.22, 2.2, (tx, -2.2, 1.1), (120, 80, 50), 8)
        t = sphere(1.3, (tx, -2.2, 2.9), (80, 170, 80), sub=1, smooth=False)
        t.scale = (1, 1, 1.15)
    # Häuser auf der anderen Seite (für Rückblick-Shots)
    for i, x in enumerate(range(-60, 61, 11)):
        box((7, 6, 5), (x, 21, 2.5), cols[(i + 3) % 6], rough=0.7)
        prism(7.6, 6.6, 2.6, roofs[(i + 1) % 3], (x, 21, 5))
    # Himmels-Wolken
    wm = mat((255, 255, 255), 0.9, 0.3, name="skycloud")
    for x, z, s in [(-30, 28, 3), (-8, 34, 4), (15, 26, 3.4), (40, 32, 4.2), (70, 28, 3.6), (95, 33, 4)]:
        e = empty((x, -60, z))
        for dx, dz, r in [(-1, 0, 1), (0, 0.4, 1.3), (1.1, 0.1, 1.05), (2, -0.1, 0.7)]:
            sphere(r * s, (dx * s, 0, dz * s), wm, e)

def build_hall():
    X = 70
    box((22, 12, 10), (X, -9, 5), (238, 232, 218), rough=0.7)
    prism(24, 2, 3.5, (215, 205, 185), (X, -2.6, 10))
    box((24, 2, 0.6), (X, -2.6, 9.7), (225, 218, 200))
    for cx in range(-9, 10, 3):
        cyl(0.45, 9.4, (X + cx, -2.6, 4.7), (250, 250, 245), 16)
    box((22, 3, 0.4), (X, -2.6, 0.2), (220, 215, 205))
    p = text_png("hall", 1024, 180, (40, 60, 160, 255), [("TOWN HALL", (255, 220, 0, 255))], 120)
    plane(9, 1.6, (X, -1.5, 8.4), img_mat(p, "hall_banner", 0.3), rot=(PI / 2, 0, PI))
    # Podium
    box((2.4, 1.4, 1.6), (X, 0.2, 0.8 + 0.4), (130, 80, 50), bevel=0.05)
    box((0.6, 0.1, 0.6), (X, -0.55, 1.4), (255, 210, 60), emit=0.3)
    # Wimpel-Kette
    for i in range(14):
        bpy.ops.mesh.primitive_cone_add(vertices=3, radius1=0.35, depth=0.7)
        f = bpy.context.object
        f.data.materials.append(mat([(240, 70, 70), (250, 200, 50), (80, 160, 240)][i % 3]))
        f.location = (X - 9.5 + i * 1.45, -1.0, 7.2 - 0.4 * math.sin(i / 13 * PI)); f.rotation_euler = (PI, 0, 0)

def build_kitchen():
    X = 200
    box((14, 12, 0.2), (X, 0, -0.1), (175, 125, 85), rough=0.6)                           # Boden
    box((14, 0.3, 8), (X, -4, 4), (250, 222, 180), rough=0.9)                              # Wand
    box((0.3, 12, 8), (X - 7, 2, 4), (245, 215, 170), rough=0.9)
    box((0.3, 12, 8), (X + 7, 2, 4), (245, 215, 170), rough=0.9)
    box((3.6, 0.1, 2.6), (X + 3.2, -3.8, 4.6), (150, 210, 255), emit=1.2)                 # Fenster
    box((4.0, 0.15, 3.0), (X + 3.2, -3.85, 4.6), (255, 255, 255))
    box((14, 1.6, 2.1), (X, -3.0, 1.05), (205, 150, 110), bevel=0.05)                       # Theke
    box((14, 1.8, 0.15), (X, -2.95, 2.15), (240, 240, 240))
    box((5, 0.8, 1.6), (X - 3.5, -3.6, 5.6), (205, 150, 110), bevel=0.05)                   # Schrank
    # Keksdose
    jar = cyl(0.55, 1.1, (X - 3.6, -2.7, 2.8), mat((200, 230, 255), 0.15, 0.1, name="jar"), 20)
    cyl(0.6, 0.15, (X - 3.6, -2.7, 3.42), (230, 120, 120), 20)
    p = text_png("cookies", 512, 160, (255, 255, 255, 255), [("COOKIES", (150, 70, 40, 255))], 90)
    plane(0.9, 0.28, (X - 3.6, -2.13, 2.9), img_mat(p, "cookie_lbl"), rot=(PI / 2, 0, PI))
    cyl(0.32, 0.08, (X - 3.6, -2.7, 2.32), (190, 130, 70), 16)           # 1 Keks übrig (leer!)
    # Teller mit Krümeln auf der Theke
    cyl(0.5, 0.05, (X - 1.5, -2.6, 2.25), (250, 250, 250), 20)

def build_class():
    X = 300
    box((14, 12, 0.2), (X, 0, -0.1), (160, 115, 80), rough=0.6)
    box((14, 0.3, 8), (X, -4, 4), (205, 228, 250), rough=0.9)
    box((0.3, 12, 8), (X - 7, 2, 4), (195, 220, 245), rough=0.9)
    box((0.3, 12, 8), (X + 7, 2, 4), (195, 220, 245), rough=0.9)
    p = text_png("board", 1200, 600, (40, 90, 60, 255),
                 [("2 + 2 = 4", (240, 240, 240, 255)), ("NO LYING!", (255, 230, 0, 255))], 150)
    box((8.4, 0.2, 4.4), (X, -3.85, 4.6), (140, 100, 60))
    plane(8, 4, (X, -3.7, 4.6), img_mat(p, "board_m", 0.2), rot=(PI / 2, 0, PI))
    for dx in (-4, 0, 4):
        box((2.6, 1.6, 0.15), (X + dx, 4.5, 1.6), (205, 160, 110))
        for lx in (-1.1, 1.1):
            box((0.12, 0.12, 1.5), (X + dx + lx, 4.5, 0.8), (90, 90, 100))
    box((3, 1.4, 1.5), (X + 3.5, -1.5, 0.75), (180, 130, 90), bevel=0.05)        # Pult
    sphere(0.3, (X + 3.0, -1.5, 1.8), (230, 40, 40), sub=2)                       # Apfel

# =================================================================== Kamera
def make_cam():
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    bpy.context.scene.camera = cam
    tgt = empty((0, 0, 0), "tgt")
    c = cam.constraints.new("TRACK_TO"); c.target = tgt
    c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    cam.data.sensor_fit = "VERTICAL"
    return cam, tgt

def ease(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)

# =================================================================== Hauptbau
def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for e in ["smile", "big", "frown", "shock", "nervous", "crumbs", "angry"]:
        FACE_MATS[e] = img_mat(face_png(e), f"face_{e}")
    world = World()
    build_town(); build_hall(); build_kitchen(); build_class()
    cast = {}
    shirts = [(60, 170, 90), (250, 170, 40), (90, 120, 230), (200, 80, 160), (240, 110, 60), (60, 190, 200)]
    pants = (50, 55, 75)
    # Straße: 4 Leute, 2 Lügner
    cast["street"] = [Char((x, 1.5, 0.15), PI + rnd.uniform(-0.3, 0.3), shirts[i], pants,
                           hair=[(70, 50, 30), None, (30, 30, 30), (200, 150, 60)][i],
                           face=["frown", "smile", "frown", "smile"][i]) for i, x in enumerate((-6, -2, 2, 6))]
    cast["liar"] = Char((-30, 1.5, 0.15), PI, shirts[0], pants, hair=(70, 50, 30), face="frown")
    cast["umb"] = [Char((x, 1.5 + (i % 2) * 1.6, 0.15), PI + rnd.uniform(-0.25, 0.25), shirts[(i + 2) % 6], pants,
                        umbrella=[(230, 60, 60), (60, 140, 230), (250, 200, 40), (120, 200, 90), (200, 90, 200)][i],
                        hair=[None, (70, 50, 30), (30, 30, 30), None, (200, 150, 60)][i])
                   for i, x in enumerate((-48, -44.5, -41, -37.5, -34))]
    cast["hero_st"] = Char((25, 1.5, 0.15), PI, (220, 40, 50), (40, 60, 120), hat="cap", face="big")
    cast["mayor"] = Char((70, -0.9, 0.35), PI, (30, 30, 50), (30, 30, 40), hat="top", face="big")
    cast["crowd"] = [Char((70 + x, 4.2 + (i % 2) * 1.4, 0.15), rnd.uniform(-0.3, 0.3), shirts[i % 6], pants,
                          hair=[(70, 50, 30), (30, 30, 30), None, (200, 150, 60), (120, 70, 40), None][i])
                     for i, x in enumerate((-7, -4.8, -2.6, 2.6, 4.8, 7))]
    cast["mom"] = Char((200, -0.6, 0), PI, (240, 120, 170), (80, 60, 120), hair=(120, 70, 40), face="big")
    cast["hero_k"] = Char((202.8, 1.4, 0), PI + 0.35, (220, 40, 50), (40, 60, 120), hat="cap", face="crumbs")
    cast["teacher"] = Char((299, -1.2, 0), PI, (130, 90, 200), (50, 50, 60), hair=(60, 40, 30), glasses=True)
    cam, tgt = make_cam()
    clouds = [RainCloud() for _ in range(3)]
    storm = RainCloud(90, (75, 75, 92))
    bolts = [bolt(1, (64, -6, 26), 24), bolt(2, (77, -4, 26), 24), bolt(3, (21, -3, 30), 28), bolt(4, (30, -8, 30), 28)]
    sparks = [sphere(0.07, (0, 0, -100), (255, 225, 60), sub=1, smooth=False, emit=1.5) for _ in range(14)]
    sweat = sphere(0.1, (0, 0, -100), (120, 200, 255), emit=0.5)
    return dict(world=world, cast=cast, cam=cam, tgt=tgt, clouds=clouds, storm=storm, bolts=bolts,
                sparks=sparks, sweat=sweat)

# =================================================================== Shots
def shot(S, name, p, T, lt):
    """Setzt Kamera, Licht, Figuren für Szene `name`, Fortschritt p (0..1). Gibt Blitz-Stärke zurück."""
    W, C, cam, tgt = S["world"], S["cast"], S["cam"], S["tgt"]
    clouds, storm = S["clouds"], S["storm"]
    for c in clouds:
        c.place(None, T, on=False)
    storm.place(None, T, on=False)
    for b in S["bolts"]:
        b.hide_render = True
    for s in S["sparks"]:
        s.location = (0, 0, -100)
    S["sweat"].location = (0, 0, -100)
    e = ease(p)
    env = DAY
    flash = 0.0
    lens = 32

    for i, c in enumerate(C["street"]):
        c.anim(T, seed=i)
    for i, c in enumerate(C["umb"]):
        c.anim(T, seed=i * 1.7)
    for i, c in enumerate(C["crowd"]):
        c.anim(T, seed=i * 2.3)
    C["teacher"].anim(T, seed=4)
    C["hero_k"].anim(T, seed=5)

    if name == "town_rain":
        # Hook: Drohnen-Shot sinkt runter auf die Straße, 2 Leute mit Regenwolke
        cam.location = lerp((6, 30, 16), (2, 17, 5.5), e)
        tgt.location = lerp((0, 0, 0.5), (0, 0, 2.6), e)
        for k, i in enumerate((0, 2)):
            h = C["street"][i].world_head()
            clouds[k].place((h.x, h.y, h.z + 2.4), T, s=0.9)
        lens = 30
    elif name == "close_rain":
        L = C["liar"]; L.anim(T, seed=1); L.set_face("frown")
        h = L.world_head()
        cam.location = lerp((-28.6, 6.5, 1.6), (-29.2, 5.2, 2.0), e)
        tgt.location = (h.x, h.y, h.z + 0.5)
        clouds[0].place((h.x, h.y, h.z + 2.3), T, s=1.0, heavy=1.0)
        lens = 35
    elif name in ("mom", "mom_rain", "mom_cookie"):
        M = C["mom"]
        M.set_face({"mom": "big", "mom_rain": "shock", "mom_cookie": "angry"}[name])
        M.anim(T, seed=2, arms_up=(name == "mom"))
        h = M.world_head()
        if name == "mom":
            cam.location = lerp((197.5, 8, 2.6), (199, 5.2, 3.0), e); tgt.location = (h.x, h.y, h.z - 0.4)
        elif name == "mom_rain":
            cam.location = lerp((199.2, 5.6, 2.4), (199.6, 4.8, 2.6), e); tgt.location = (h.x, h.y, h.z + 0.6)
            drop = 1 - ease(min(1, lt / 0.35))
            clouds[0].place((h.x, h.y, h.z + 2.3 + drop * 5), T, s=1.0, on=True, heavy=0.2 + 0.8 * (1 - drop))
        else:
            # erst Keksdose, dann Mama
            k = ease(p * 1.6)
            cam.location = lerp((195.5, 1.2, 3.0), (198.4, 5.2, 3.2), k)
            tgt.location = lerp((196.4, -2.7, 2.8), (h.x, h.y, h.z - 0.2), k)
        env = DAY
    elif name in ("teacher", "teacher_rain"):
        Tc = C["teacher"]; Tc.set_face("smile" if name == "teacher" else "shock")
        h = Tc.world_head()
        if name == "teacher":
            cam.location = lerp((303, 8, 3.0), (300.5, 5.0, 3.0), e); tgt.location = (h.x + 0.6, h.y, h.z - 0.2)
        else:
            cam.location = lerp((299.5, 5.0, 2.4), (299.4, 4.4, 2.6), e); tgt.location = (h.x, h.y, h.z + 0.6)
            drop = 1 - ease(min(1, lt / 0.35))
            clouds[0].place((h.x, h.y, h.z + 2.3 + drop * 5), T, s=1.0, heavy=0.2 + 0.8 * (1 - drop))
    elif name in ("mayor", "mayor_storm"):
        Mm = C["mayor"]
        st = name == "mayor_storm"
        Mm.set_face("shock" if st else "big")
        Mm.anim(T, seed=3, arms_up=not st)
        h = Mm.world_head()
        if not st:
            cam.location = lerp((66, 15, 6.5), (69.3, 10, 5.2), e); tgt.location = (70, -1, 3.0)
        else:
            cam.location = lerp((70, 5.5, 1.6), (70, 4.4, 1.4), e); tgt.location = (h.x, h.y, h.z + 1.8)
            storm.place((h.x, h.y, h.z + 3.4), T, s=2.0, fall=2.4, heavy=0.8)
            env = STORM
            for k, t0 in enumerate((0.15, 0.55)):
                if t0 < p < t0 + 0.14:
                    S["bolts"][k].hide_render = False
                    flash = 1 - (p - t0) / 0.14
            for c in C["crowd"]:
                c.set_face("shock")
    elif name == "umbrellas":
        cam.location = lerp((-44, 17, 6.5), (-40, 14, 5.0), e); tgt.location = lerp((-42, 1.5, 3.0), (-40.5, 1.5, 3.2), e)
        for k, i in enumerate((1, 3)):
            h = C["umb"][i].world_head()
            clouds[k].place((h.x + 0.6, h.y, h.z + 3.6), T, s=0.8)
        env = GLOOMY
        lens = 26
    elif name in ("hero", "hero_dark"):
        Hh = C["hero_st"]
        Hh.set_face("big" if name == "hero" else "frown")
        Hh.anim(T, seed=6, arms_up=(name == "hero" and p > 0.4))
        h = Hh.world_head()
        if name == "hero":
            cam.location = lerp((27.5, 8.5, 1.3), (25.6, 5.2, 2.0), e); tgt.location = (h.x, h.y, h.z - 0.3)
            for i, s in enumerate(S["sparks"]):
                a = T * 1.6 + i * 2 * PI / len(S["sparks"])
                s.location = (h.x + math.cos(a) * 1.6, h.y + math.sin(a) * 0.8, h.z - 0.6 + math.sin(a * 2 + T * 3) * 0.6)
        else:
            cam.location = lerp((25.0, 4.8, 2.4), (25.0, 4.0, 2.5), e); tgt.location = (h.x, h.y, h.z + 0.3)
            env = mix_env(DAY, DUSK, e)
    elif name == "hero_no":
        Hk = C["hero_k"]; h = Hk.world_head()
        cam.location = lerp((203.8, 4.6, 2.5), (203.5, 3.9, 2.6), e); tgt.location = (h.x, h.y, h.z)
        k = (T * 1.2) % 1.0
        S["sweat"].location = (h.x + 0.55, h.y - 0.3, h.z + 0.25 - k * 0.6)
    elif name == "final":
        Hh = C["hero_st"]; Hh.set_face("shock"); Hh.anim(T, seed=6)
        h = Hh.world_head()
        cam.location = lerp((25, 7.5, 2.0), (25, 15, 4), e); tgt.location = lerp((h.x, h.y, h.z + 1), (h.x, h.y, h.z + 5), e)
        storm.place((h.x, h.y, h.z + 3.2 + e * 2.5), T, s=1.6 + e * 3.0, fall=2.6, heavy=1.0)
        env = STORM
        for k, (t0, b) in enumerate(((0.08, 2), (0.5, 3))):
            if t0 < p < t0 + 0.12:
                S["bolts"][b].hide_render = False
                flash = 1 - (p - t0) / 0.12
        lens = 28

    env = dict(env)
    if flash > 0:
        env["strength"] = env["strength"] + 2.5 * flash
        env["sun"] = env["sun"] + 4 * flash
    W.set(env["low"], env["high"], env["strength"], env["sun"], env.get("sun_col", (255, 245, 225)))
    cam.data.lens = lens
    return flash

# =================================================================== Main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--frames", default="/tmp/render3d_frames")
    ap.add_argument("--samples", type=int, default=12)
    ap.add_argument("--preview", type=int, default=0, help="nur jede N-te Szene-Mitte rendern")
    ap.add_argument("--only", default=None)
    ap.add_argument("--scale", type=float, default=0.75, help="Render-Auflösung relativ zu 720x1280")
    a = ap.parse_args()
    os.makedirs(a.frames, exist_ok=True)

    tl_path = os.path.join(a.frames, "timeline.json")
    if os.path.exists(tl_path):
        tl = json.load(open(tl_path))
        segs, total, wav = tl["segs"], tl["total"], tl["wav"]
    else:
        segs, total, wav = tv.build_timeline()
        keep = os.path.join(a.frames, "mix.wav"); os.replace(wav, keep); wav = keep
        json.dump(dict(segs=segs, total=total, wav=wav), open(tl_path, "w"))

    build()
    setup_render(a.samples)
    bpy.context.scene.render.resolution_percentage = int(a.scale * 100)
    S = SCENE
    nfr = int(total * FPS)

    def seg_at(t):
        for s in segs:
            if s["t0"] <= t < s["t0"] + s["dur"]:
                return s
        return segs[0] if t < segs[0]["t0"] else segs[-1]

    todo = list(range(nfr))
    if a.preview:
        todo = [int((s["t0"] + s["dur"] * 0.6) * FPS) for s in segs]
    if a.only:
        todo = [f for f in todo if seg_at(f / FPS)["sc"] == a.only]
    t_start = time.time(); done = 0
    for f in todo:
        fp = os.path.join(a.frames, f"f{f:05d}.png")
        if os.path.exists(fp):
            continue
        t = f / FPS
        sg = seg_at(t)
        lt = max(0.0, t - sg["t0"])
        shot(S, sg["sc"], lt / sg["dur"], t, lt)
        bpy.context.scene.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        done += 1
        el = time.time() - t_start
        print(f"frame {f}/{nfr} {sg['sc']}  {el / done:.1f}s/frame", flush=True)

    if a.preview or a.only:
        return
    # Untertitel + Encode
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "720x1280",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", a.out],
                          stdin=subprocess.PIPE)
    for f in range(nfr):
        t = f / FPS
        sg = seg_at(t)
        im = Image.open(os.path.join(a.frames, f"f{f:05d}.png")).convert("RGB")
        if im.size != (720, 1280):
            im = im.resize((720, 1280), Image.LANCZOS)
        cur = None
        for wt0, w, e in sg["words"]:
            if t >= wt0:
                cur = (w, t - wt0, e)
        if cur:
            if sg["sc"] == "final":
                tv.caption(im, cur[0], cur[1], True, color=(255, 255, 255), y=330)
            else:
                tv.caption(im, cur[0], cur[1], cur[2])
        ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait()
    print("fertig:", a.out, flush=True)

SCENE = None
_build = build
def build():
    global SCENE
    SCENE = _build()

if __name__ == "__main__":
    main()
