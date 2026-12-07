"""Test-Reel: "In this town, every lie makes it rain."
Rendert 720x1280 @30fps mit Pillow, Stimme mit espeak-ng, Musik mit numpy.
Aufruf: python3 tools/test_video.py OUT.mp4
"""
import math, os, random, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
CW, CH = 864, 1536          # Canvas größer -> Kamera-Zoom per Crop
FPS = 30
SR = 44100
FONT = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
random.seed(7)
TMP = tempfile.mkdtemp()

# ---------------------------------------------------------------- Skript
# (Satz, Szene, Kamera-Zoom start, ende, Emphase-Wörter)
SCRIPT = [
    ("In this town, every lie makes it rain.", "town_rain", 1.0, 1.15, {"lie", "rain"}),
    ("But only on you.", "close_rain", 1.05, 1.2, {"you"}),
    ("Mom says she loves my cooking.", "mom", 1.0, 1.12, {"loves"}),
    ("Rain.", "mom_rain", 1.12, 1.2, {"rain"}),
    ("My teacher says she is not tired.", "teacher", 1.0, 1.12, {"tired"}),
    ("Rain.", "teacher_rain", 1.12, 1.2, {"rain"}),
    ("The mayor says taxes will go down.", "mayor", 1.0, 1.1, {"taxes"}),
    ("Thunderstorm.", "mayor_storm", 1.1, 1.25, {"thunderstorm"}),
    ("So everyone carries an umbrella.", "umbrellas", 1.0, 1.1, {"umbrella"}),
    ("Except me. I never lie.", "hero", 1.0, 1.15, {"never", "me"}),
    ("Until today.", "hero_dark", 1.1, 1.2, {"today"}),
    ("Mom asked: did you eat the last cookie?", "mom_cookie", 1.0, 1.15, {"cookie"}),
    ("I said... no.", "hero_no", 1.1, 1.3, {"no"}),
    (None, "final", 1.0, 1.2, set()),
]

# ---------------------------------------------------------------- Stimme
def tts(text, i):
    p = os.path.join(TMP, f"v{i}.wav")
    subprocess.run(["espeak-ng", "-v", "en-us+m3", "-s", "165", "-p", "70", "-w", p, text], check=True)
    with wave.open(p) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    # auf SR resamplen
    n = int(len(a) * SR / sr)
    a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
    # Stille vorne/hinten weg
    nz = np.where(np.abs(a) > 0.02)[0]
    return a[nz[0]:nz[-1] + 1] if len(nz) else a

# ---------------------------------------------------------------- Zeichnen
SKIN = (255, 204, 150)

def sky(top, bot):
    im = Image.new("RGB", (CW, CH))
    d = ImageDraw.Draw(im)
    for y in range(CH):
        k = y / CH
        d.line([(0, y), (CW, y)], fill=tuple(int(top[j] * (1 - k) + bot[j] * k) for j in range(3)))
    return im

def cloud(d, cx, cy, s, col=(255, 255, 255)):
    for dx, dy, r in [(-60, 10, 45), (-20, -15, 60), (35, -5, 55), (70, 15, 40), (0, 20, 50)]:
        d.ellipse([cx + dx * s - r * s, cy + dy * s - r * s, cx + dx * s + r * s, cy + dy * s + r * s], fill=col)

def town_bg(top, bot, ground=(110, 190, 90)):
    im = sky(top, bot)
    d = ImageDraw.Draw(im)
    for x, y, s in [(150, 230, 1.0), (620, 170, 1.3), (430, 330, 0.8)]:
        cloud(d, x, y, s)
    gy = 900
    houses = [(-20, (230, 120, 110)), (200, (130, 170, 230)), (420, (250, 210, 120)), (640, (170, 130, 210))]
    for hx, col in houses:
        w, h = 200, 230
        d.rectangle([hx, gy - h, hx + w, gy], fill=col)
        d.polygon([(hx - 15, gy - h), (hx + w / 2, gy - h - 110), (hx + w + 15, gy - h)], fill=(90, 70, 80))
        d.rectangle([hx + 80, gy - 100, hx + 125, gy], fill=(120, 80, 50))
        for wx in (hx + 25, hx + 140):
            d.rectangle([wx, gy - 190, wx + 40, gy - 140], fill=(255, 245, 200), outline=(255, 255, 255), width=5)
    d.rectangle([0, gy, CW, CH], fill=ground)
    d.rectangle([0, gy + 20, CW, gy + 90], fill=(200, 200, 205))       # Gehweg
    d.rectangle([0, gy + 300, CW, gy + 520], fill=(70, 70, 80))        # Straße
    for x in range(0, CW, 140):
        d.rectangle([x, gy + 405, x + 70, gy + 415], fill=(255, 255, 255))
    return im

def room_bg(wall, floor, board=False, cookie=False):
    im = Image.new("RGB", (CW, CH), wall)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 1000, CW, CH], fill=floor)
    if board:
        d.rectangle([90, 250, 780, 650], fill=(40, 90, 60), outline=(140, 100, 60), width=18)
        f = ImageFont.truetype(FONT, 60)
        d.text((150, 300), "2 + 2 = 4", font=f, fill=(240, 240, 240))
        d.text((150, 420), "NO LYING!", font=f, fill=(255, 230, 0))
    else:
        d.rectangle([520, 250, 800, 560], fill=(140, 200, 255), outline=(255, 255, 255), width=16)
        cloud(d, 640, 380, 0.6)
        d.rectangle([0, 760, CW, 1000], fill=(200, 150, 110))          # Theke
        d.rectangle([0, 740, CW, 770], fill=(235, 235, 235))
    if cookie:
        d.rounded_rectangle([90, 560, 250, 745], 30, fill=(200, 230, 255), outline=(255, 255, 255), width=6)
        d.ellipse([130, 690, 175, 735], fill=(190, 130, 70))
        f = ImageFont.truetype(FONT, 34)
        d.text((112, 600), "COOKIES", font=f, fill=(150, 70, 40))
    return im

def hall_bg(dark=0.0):
    im = town_bg((90, 160, 255), (190, 225, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([110, 420, 760, 900], fill=(235, 230, 215))
    d.polygon([(80, 420), (435, 250), (790, 420)], fill=(200, 190, 170))
    for x in range(150, 740, 110):
        d.rectangle([x, 470, x + 40, 900], fill=(250, 250, 245))
    d.rectangle([220, 380, 650, 450], fill=(40, 60, 160))
    d.text((265, 388), "TOWN HALL", font=ImageFont.truetype(FONT, 52), fill=(255, 220, 0))
    return im

def darken(im, k, tint=(30, 25, 60)):
    if k <= 0:
        return im.copy()
    return Image.blend(im, Image.new("RGB", im.size, tint), min(k, 1) * 0.7)

def char(d, cx, fy, s, shirt, pants, face="smile", hair=None, hat=None, glasses=False,
         umbrella=None, bob=0.0, crumbs=False, sweat=0.0, arms_up=False):
    fy += bob
    # Beine
    d.rectangle([cx - 60 * s, fy - 110 * s, cx - 4 * s, fy], fill=pants)
    d.rectangle([cx + 4 * s, fy - 110 * s, cx + 60 * s, fy], fill=pants)
    tt = fy - 230 * s
    d.rectangle([cx - 62 * s, tt, cx + 62 * s, fy - 106 * s], fill=shirt)
    # Arme
    if arms_up:
        d.rectangle([cx - 110 * s, tt - 100 * s, cx - 64 * s, tt + 20 * s], fill=SKIN)
        d.rectangle([cx + 64 * s, tt - 100 * s, cx + 110 * s, tt + 20 * s], fill=SKIN)
    else:
        d.rectangle([cx - 110 * s, tt, cx - 64 * s, tt + 115 * s], fill=shirt)
        d.rectangle([cx + 64 * s, tt, cx + 110 * s, tt + 115 * s], fill=shirt)
        d.rectangle([cx - 110 * s, tt + 85 * s, cx - 64 * s, tt + 125 * s], fill=SKIN)
        d.rectangle([cx + 64 * s, tt + 85 * s, cx + 110 * s, tt + 125 * s], fill=SKIN)
    # Kopf
    hs = 120 * s
    ht = tt - hs - 4 * s
    d.rounded_rectangle([cx - hs / 2, ht, cx + hs / 2, tt - 4 * s], 22 * s, fill=SKIN)
    if hair:
        d.rounded_rectangle([cx - hs / 2 - 4 * s, ht - 14 * s, cx + hs / 2 + 4 * s, ht + 28 * s], 14 * s, fill=hair)
    if hat == "top":
        d.rectangle([cx - 80 * s, ht - 4 * s, cx + 80 * s, ht + 14 * s], fill=(25, 25, 30))
        d.rectangle([cx - 50 * s, ht - 110 * s, cx + 50 * s, ht], fill=(25, 25, 30))
        d.rectangle([cx - 50 * s, ht - 30 * s, cx + 50 * s, ht - 14 * s], fill=(200, 30, 40))
    if hat == "cap":
        d.rounded_rectangle([cx - hs / 2 - 4 * s, ht - 18 * s, cx + hs / 2 + 4 * s, ht + 26 * s], 16 * s, fill=(40, 110, 230))
        d.rectangle([cx, ht + 10 * s, cx + 95 * s, ht + 26 * s], fill=(30, 85, 190))
    ey = ht + 58 * s
    er = 9 * s
    if face == "shock":
        er = 13 * s
    for ex in (cx - 25 * s, cx + 25 * s):
        d.ellipse([ex - er, ey - er * 1.3, ex + er, ey + er * 1.3], fill=(30, 30, 30))
    if glasses:
        for ex in (cx - 25 * s, cx + 25 * s):
            d.ellipse([ex - 20 * s, ey - 20 * s, ex + 20 * s, ey + 20 * s], outline=(30, 30, 30), width=max(2, int(5 * s)))
    my = ht + 88 * s
    if face == "smile":
        d.arc([cx - 28 * s, my - 24 * s, cx + 28 * s, my + 12 * s], 20, 160, fill=(30, 30, 30), width=max(2, int(6 * s)))
    elif face == "big":
        d.chord([cx - 32 * s, my - 22 * s, cx + 32 * s, my + 22 * s], 0, 180, fill=(170, 30, 40))
    elif face == "frown":
        d.arc([cx - 25 * s, my - 4 * s, cx + 25 * s, my + 28 * s], 200, 340, fill=(30, 30, 30), width=max(2, int(6 * s)))
    elif face == "shock":
        d.ellipse([cx - 13 * s, my - 10 * s, cx + 13 * s, my + 18 * s], fill=(60, 20, 20))
    elif face == "nervous":
        pts = [(cx - 28 * s + i * 8 * s, my + (5 if i % 2 else -3) * s) for i in range(8)]
        d.line(pts, fill=(30, 30, 30), width=max(2, int(5 * s)))
    elif face == "angry":
        d.line([cx - 40 * s, ey - 28 * s, cx - 10 * s, ey - 16 * s], fill=(30, 30, 30), width=max(2, int(6 * s)))
        d.line([cx + 40 * s, ey - 28 * s, cx + 10 * s, ey - 16 * s], fill=(30, 30, 30), width=max(2, int(6 * s)))
        d.line([cx - 20 * s, my + 6 * s, cx + 20 * s, my + 6 * s], fill=(30, 30, 30), width=max(2, int(6 * s)))
    if crumbs:
        for dx, dy in [(-38, 100), (30, 96), (-12, 106), (40, 108)]:
            d.ellipse([cx + dx * s - 5 * s, ht + dy * s - 5 * s, cx + dx * s + 5 * s, ht + dy * s + 5 * s], fill=(150, 95, 45))
    if sweat > 0:
        sx, sy = cx + 52 * s, ht + 30 * s + sweat * 40 * s
        d.ellipse([sx - 10 * s, sy - 6 * s, sx + 10 * s, sy + 22 * s], fill=(120, 200, 255))
    if umbrella:
        uy = ht - 70 * s
        d.line([cx + 70 * s, uy, cx + 70 * s, tt + 100 * s], fill=(60, 60, 60), width=max(2, int(6 * s)))
        d.pieslice([cx + 70 * s - 140 * s, uy - 90 * s, cx + 70 * s + 140 * s, uy + 90 * s], 180, 360, fill=umbrella)
    return ht  # Kopf-Oberkante

def rain_cloud(d, cx, top, s, t, dark=False, heavy=1.0):
    col = (70, 70, 85) if dark else (150, 155, 170)
    cy = top - 130 * s
    cloud(d, cx, cy, 1.1 * s, col)
    n = int(26 * heavy)
    for i in range(n):
        rx = cx + (((i * 37) % 200) - 100) * s
        ph = (t * 2.6 + i * 0.137) % 1.0
        ry = cy + 40 * s + ph * 320 * s
        d.line([rx, ry, rx - 4 * s, ry + 26 * s], fill=(120, 170, 255), width=max(2, int(5 * s)))

def bolt(d, x, y0, y1, seed):
    r = random.Random(seed)
    pts, y = [(x, y0)], y0
    while y < y1:
        y += r.randint(50, 90)
        x += r.randint(-60, 60)
        pts.append((x, y))
    d.line(pts, fill=(255, 255, 200), width=14)
    d.line(pts, fill=(255, 255, 255), width=6)

# vorbereitete Hintergründe
BG_DAY = town_bg((80, 150, 255), (190, 225, 255))
BG_STORM = darken(town_bg((60, 60, 90), (120, 120, 140), (80, 120, 70)), 0.6)
BG_KITCHEN = room_bg((250, 222, 180), (170, 120, 85))
BG_KITCHEN_C = room_bg((250, 222, 180), (170, 120, 85), cookie=True)
BG_CLASS = room_bg((210, 230, 250), (150, 110, 80), board=True)
BG_HALL = hall_bg()

HERO = dict(shirt=(220, 40, 50), pants=(40, 60, 120), hat="cap")
MOM = dict(shirt=(240, 120, 170), pants=(80, 60, 120), hair=(120, 70, 40))
TEACH = dict(shirt=(130, 90, 200), pants=(50, 50, 60), hair=(60, 40, 30), glasses=True)
MAYOR = dict(shirt=(30, 30, 50), pants=(30, 30, 40), hat="top")

def scene(name, lt, dur, T):
    p = lt / max(dur, 1e-3)
    bob = math.sin(T * 6) * 4
    flash = 0.0
    if name == "town_rain":
        im = BG_DAY.copy(); d = ImageDraw.Draw(im)
        people = [(160, 1180, 0.8, (60, 170, 90), "frown", True), (360, 1230, 0.85, (250, 170, 40), "smile", False),
                  (560, 1190, 0.8, (90, 120, 230), "frown", True), (730, 1250, 0.85, (200, 80, 160), "smile", False)]
        for i, (x, y, s, sh, f, liar) in enumerate(people):
            top = char(d, x + math.sin(T * 1.5 + i) * 15, y, s, sh, (50, 50, 70), face=f, bob=bob)
            if liar:
                rain_cloud(d, x + math.sin(T * 1.5 + i) * 15, top, s, T)
    elif name == "close_rain":
        im = BG_DAY.copy(); d = ImageDraw.Draw(im)
        top = char(d, 432, 1500, 2.2, (60, 170, 90), (50, 50, 70), face="frown", hair=(70, 50, 30), bob=bob)
        rain_cloud(d, 432, top, 2.0, T, heavy=1.6)
    elif name in ("mom", "mom_rain"):
        im = BG_KITCHEN.copy(); d = ImageDraw.Draw(im)
        top = char(d, 432, 1450, 2.0, face="big" if name == "mom" else "shock", bob=bob, **MOM)
        if name == "mom_rain":
            rain_cloud(d, 432, top + (1 - min(p * 4, 1)) * -400, 1.8, T, heavy=1.5)
    elif name in ("teacher", "teacher_rain"):
        im = BG_CLASS.copy(); d = ImageDraw.Draw(im)
        top = char(d, 432, 1480, 2.0, face="smile" if name == "teacher" else "shock", bob=bob, **TEACH)
        if name == "teacher_rain":
            rain_cloud(d, 432, top + (1 - min(p * 4, 1)) * -400, 1.8, T, heavy=1.5)
    elif name in ("mayor", "mayor_storm"):
        storm = name == "mayor_storm"
        im = darken(BG_HALL, 0.75 if storm else 0); d = ImageDraw.Draw(im)
        d.rectangle([330, 1050, 540, 1300], fill=(130, 80, 50))      # Rednerpult
        top = char(d, 435, 1120, 1.5, face="shock" if storm else "big", bob=bob, arms_up=not storm, **MAYOR)
        d.rectangle([330, 1050, 540, 1300], fill=(130, 80, 50))
        for i, x in enumerate((90, 250, 620, 780)):
            char(d, x, 1620, 1.4, [(70, 150, 90), (230, 160, 40), (90, 120, 230), (200, 80, 160)][i], (50, 50, 70), bob=-bob)
        if storm:
            rain_cloud(d, 435, top - 60, 2.4, T, dark=True, heavy=2.5)
            for k, t0 in enumerate((0.15, 0.55)):
                if t0 < p < t0 + 0.12:
                    bolt(d, 300 + 250 * k, 150, 950, k)
                    flash = 1 - (p - t0) / 0.12
    elif name == "umbrellas":
        im = darken(BG_DAY, 0.3); d = ImageDraw.Draw(im)
        cols = [(230, 60, 60), (60, 140, 230), (250, 200, 40), (120, 200, 90), (200, 90, 200)]
        for i, x in enumerate((120, 300, 470, 640, 800)):
            y = 1200 + (i % 2) * 120
            char(d, x, y, 0.85, cols[(i + 2) % 5], (50, 50, 70), face="smile", umbrella=cols[i], bob=bob * (1 if i % 2 else -1))
    elif name in ("hero", "hero_dark"):
        k = 0 if name == "hero" else p
        im = darken(BG_DAY, k * 0.9); d = ImageDraw.Draw(im)
        char(d, 432, 1520, 2.3, face="big" if name == "hero" else "frown", bob=bob, **HERO)
        if name == "hero":
            for i in range(10):                                         # Glitzer
                a = T * 2 + i
                x, y = 432 + math.cos(a) * 330, 700 + math.sin(a * 1.3) * 300
                r = 8 + 6 * math.sin(T * 8 + i)
                d.polygon([(x, y - r * 2), (x + r, y), (x, y + r * 2), (x - r, y)], fill=(255, 240, 120))
    elif name == "mom_cookie":
        im = BG_KITCHEN_C.copy(); d = ImageDraw.Draw(im)
        char(d, 520, 1450, 2.0, face="angry", bob=bob, **MOM)
    elif name == "hero_no":
        im = darken(BG_KITCHEN, 0.2); d = ImageDraw.Draw(im)
        char(d, 432, 1560, 2.6, face="nervous", crumbs=True, sweat=(T * 1.5) % 1, bob=bob * 0.5, **HERO)
    elif name == "final":
        im = BG_STORM.copy(); d = ImageDraw.Draw(im)
        top = char(d, 432, 1300, 1.3, face="shock", **HERO)
        grow = 1 + p * 1.6
        rain_cloud(d, 432, top, 1.5 * grow, T, dark=True, heavy=3)
        if 0.05 < p < 0.2 or 0.5 < p < 0.6:
            bolt(d, 250 + (p > 0.4) * 300, 0, 1100, int(p > 0.4) + 5)
            flash = 0.8
    else:
        im = Image.new("RGB", (CW, CH))
    return im, flash

# ---------------------------------------------------------------- Untertitel
FONTS = {}
def font(sz):
    if sz not in FONTS:
        FONTS[sz] = ImageFont.truetype(FONT, sz)
    return FONTS[sz]

def caption(im, word, age, emph, color=(255, 228, 0), y=930):
    if not word:
        return
    d = ImageDraw.Draw(im)
    base = 96 if emph else 74
    pop = 1 + 0.18 * max(0, 1 - age / 0.09)
    f = font(int(base * pop))
    bw = d.textbbox((0, 0), word, font=f, stroke_width=9)
    x = (W - (bw[2] - bw[0])) / 2 - bw[0]
    d.text((x, y - (bw[3] - bw[1]) / 2 - bw[1]), word, font=f, fill=color, stroke_width=9, stroke_fill=(0, 0, 0))

# ---------------------------------------------------------------- Audio
def synth_music(n):
    t = np.arange(n) / SR
    bpm = 100
    beat = 60 / bpm
    chords = [[261.6, 329.6, 392.0], [220.0, 261.6, 329.6], [174.6, 220.0, 261.6], [196.0, 246.9, 293.7]]
    out = np.zeros(n, np.float32)
    bar = beat * 4
    for ci in range(int(t[-1] / bar) + 1):
        ch = chords[ci % 4]
        s0, s1 = int(ci * bar * SR), min(n, int((ci + 1) * bar * SR))
        tt = t[s0:s1] - ci * bar
        env = np.minimum(1, tt / 0.3) * np.minimum(1, (bar - tt) / 0.3)
        for f in ch:
            out[s0:s1] += 0.06 * env * (np.sin(2 * np.pi * f / 2 * tt) + 0.3 * np.sin(2 * np.pi * f * tt))
        for k in range(8):                                             # Pluck-Arpeggio
            st = s0 + int(k * beat / 2 * SR)
            if st >= n: break
            m = min(n - st, int(0.4 * SR))
            tk = np.arange(m) / SR
            out[st:st + m] += 0.08 * np.sin(2 * np.pi * ch[k % 3] * 2 * tk) * np.exp(-tk * 9)
    for b in range(int(t[-1] / beat) + 1):                             # Kick
        st = int(b * beat * SR); m = min(n - st, int(0.2 * SR))
        if m <= 0: break
        tk = np.arange(m) / SR
        out[st:st + m] += 0.35 * np.sin(2 * np.pi * (50 + 80 * np.exp(-tk * 30)) * tk) * np.exp(-tk * 18)
    return out

def noise(n, smooth):
    x = np.random.default_rng(1).standard_normal(n).astype(np.float32)
    return np.convolve(x, np.ones(smooth) / smooth, mode="same")

# ---------------------------------------------------------------- Main
def main(out):
    # Timeline bauen
    segs, voice_parts, T = [], [], 0.25
    for i, (text, sc, z0, z1, emph) in enumerate(SCRIPT):
        if text:
            v = tts(text, i)
            dur = len(v) / SR + 0.18
            words = [w.strip(".,:?!") for w in text.split()]
            words = [w for w in text.replace("...", "… ").split()]
            clean = [w.strip(".,:!") for w in words]
            L = sum(len(w) + 2 for w in clean)
            wt, acc = [], 0
            vd = len(v) / SR
            for w in clean:
                wt.append((T + acc / L * vd, w.strip("…"), w.lower().strip("?…") in emph))
                acc += len(w) + 2
            voice_parts.append((T, v))
        else:
            dur, wt = 2.6, [(T + 0.3, "PART 2?", True)]
        segs.append(dict(t0=T, dur=dur, sc=sc, z0=z0, z1=z1, words=wt))
        T += dur
    total = T + 0.1
    n = int(total * SR)

    # Audio mischen
    voice = np.zeros(n, np.float32)
    for t0, v in voice_parts:
        s = int(t0 * SR); voice[s:s + len(v)] += v[: n - s]
    voice /= max(1e-6, np.abs(voice).max())
    mus = synth_music(n) * 0.33
    rain = noise(n, 6) * 0.0
    sfx = np.zeros(n, np.float32)
    rn = noise(n, 4)
    for sg in segs:
        s0, s1 = int(sg["t0"] * SR), int((sg["t0"] + sg["dur"]) * SR)
        if "rain" in sg["sc"] or "storm" in sg["sc"] or sg["sc"] == "final":
            sfx[s0:s1] += rn[s0:s1] * (0.25 if sg["sc"] != "final" else 0.4)
        if sg["sc"] in ("mayor_storm", "final"):
            thunder = noise(int(2.2 * SR), 60) * np.exp(-np.arange(int(2.2 * SR)) / SR * 2.2) * 6
            st = s0 + int(0.1 * sg["dur"] * SR)
            m = min(len(thunder), n - st); sfx[st:st + m] += thunder[:m]
        if sg["sc"] == "final":
            mus[s0:] *= np.linspace(1, 0, n - s0)                       # Musik weg, nur Sturm
    mix = voice * 0.9 + mus + sfx
    mix /= max(1e-6, np.abs(mix).max()) / 0.95
    wav = os.path.join(TMP, "mix.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())

    # Video rendern
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out],
                          stdin=subprocess.PIPE)
    frames = int(total * FPS)
    for fi in range(frames):
        t = fi / FPS
        sg = segs[-1]
        for s in segs:
            if s["t0"] <= t < s["t0"] + s["dur"]:
                sg = s; break
        if t < segs[0]["t0"]:
            sg = segs[0]
        lt = max(0, t - sg["t0"])
        im, flash = scene(sg["sc"], lt, sg["dur"], t)
        # Kamera: sanfter Push-in
        p = min(1, lt / sg["dur"])
        p = p * p * (3 - 2 * p)
        z = sg["z0"] + (sg["z1"] - sg["z0"]) * p
        cw, ch = CW / (1.2 * z) * 1.2, CH / (1.2 * z) * 1.2
        cw, ch = CW / z, CH / z
        cx, cy = CW / 2, CH / 2 + 40 * (z - 1)
        im = im.crop((int(cx - cw / 2), int(cy - ch / 2), int(cx + cw / 2), int(cy + ch / 2))).resize((W, H), Image.BILINEAR)
        if flash > 0:
            im = Image.blend(im, Image.new("RGB", (W, H), (255, 255, 255)), flash * 0.7)
        # Wort
        cur = None
        for wt0, w, e in sg["words"]:
            if t >= wt0:
                cur = (w, t - wt0, e)
        if cur:
            if sg["sc"] == "final":
                caption(im, cur[0], cur[1], True, color=(255, 255, 255), y=380)
            else:
                caption(im, cur[0], cur[1], cur[2])
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    ff.wait()
    print(f"fertig: {out}  ({total:.1f} s, {frames} frames)")

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test_video.mp4")
