"""Baut index.html aus timeline.json (Stimme/Timing aus tools/test_video.build_timeline).
Aufruf: python3 gen.py TIMELINE.json
"""
import html, json, shutil, subprocess, sys, os

tl = json.load(open(sys.argv[1]))
segs, total = tl["segs"], round(tl["total"], 3)
os.makedirs("assets", exist_ok=True)
# Whoosh bei jedem Schnitt + tiefer Hit bei betonten Wörtern
import numpy as np, wave
with wave.open(tl["wav"]) as w:
    SR = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32767
rng = np.random.default_rng(7)
def whoosh(d=0.32):
    n = int(d * SR); t = np.arange(n) / SR; wn = rng.standard_normal(n)
    out = np.zeros(n); y = 0.0
    for i in range(n):                                   # Tiefpass mit wanderndem Cutoff
        a = 0.02 + 0.5 * np.sin(np.pi * t[i] / d) ** 2; y += a * (wn[i] - y); out[i] = y
    return out * np.sin(np.pi * t / d) ** 1.5 * 0.5
def hit(d=0.35):
    t = np.arange(int(d * SR)) / SR
    return np.sin(2 * np.pi * (45 + 60 * np.exp(-t * 25)) * t) * np.exp(-t * 9) * 0.45
W0 = whoosh()
for s in segs[1:]:
    st = int((s["t0"] - 0.16) * SR); m = min(len(W0), len(x) - st); x[st:st + m] += W0[:m]
H0 = hit()
for s in segs:
    for t0, w_, emph in s["words"]:
        if emph:
            st = int(t0 * SR); m = min(len(H0), len(x) - st); x[st:st + m] += H0[:m]
x /= max(1.0, np.abs(x).max() / 0.97)
src = os.path.join(os.path.dirname(tl["wav"]), "mix_sfx.wav")
with wave.open(src, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype(np.int16).tobytes())
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "44100",
                "assets/mix.wav"], check=True)

caps, tweens = [], []
n = 0
for s in segs:
    end = s["t0"] + s["dur"]
    ws = s["words"]
    for i, (t0, w, emph) in enumerate(ws):
        t1 = ws[i + 1][0] if i + 1 < len(ws) else end
        n += 1
        cls = "cap final" if s["sc"] == "final" else ("cap big" if emph else "cap")
        caps.append(f'      <div id="w{n}" class="clip {cls}" data-start="{t0:.3f}" data-duration="{max(0.05, t1 - t0):.3f}" '
                    f'data-track-index="1"><span>{html.escape(w)}</span></div>')
        if emph:
            tweens.append(f'      tl.from("#w{n} span", {{ scale: 1.7, rotation: {-7 if n % 2 else 7}, duration: 0.14, ease: "back.out(4)" }}, {t0:.3f});')
        else:
            tweens.append(f'      tl.from("#w{n} span", {{ scale: 1.28, y: 10, duration: 0.09, ease: "back.out(3)" }}, {t0:.3f});')

segs_js = json.dumps([dict(t0=s["t0"], dur=s["dur"], sc=s["sc"]) for s in segs])
out = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=720, height=1280" />
<script src="lib/gsap.js"></script>
<script type="importmap">{{ "imports": {{ "three": "./lib/three.js" }} }}</script>
<style>
  html, body {{ margin: 0; width: 720px; height: 1280px; overflow: hidden; background: #000; }}
  #root {{ width: 720px; height: 1280px; position: relative; overflow: hidden; }}
  #gl {{ position: absolute; inset: 0; width: 720px; height: 1280px; }}
  #flash {{ position: absolute; inset: 0; background: #fff; opacity: 0; pointer-events: none; }}
  .cap {{ position: absolute; left: 0; right: 0; top: 850px; height: 160px; display: flex; align-items: center;
          justify-content: center; font-family: Inter, sans-serif; font-weight: 900; }}
  .cap span {{ display: inline-block; font-size: 74px; color: #ffe400; -webkit-text-stroke: 12px #000;
               paint-order: stroke fill; letter-spacing: -0.01em;
               filter: drop-shadow(0 6px 0 rgba(0,0,0,0.55)); }}
  .cap.big span {{ font-size: 100px; color: #ffe400; filter: drop-shadow(0 6px 0 rgba(0,0,0,0.55)) drop-shadow(0 0 18px rgba(255,200,0,0.55)); }}
  .cap.final {{ top: 250px; }}
  .cap.final span {{ font-size: 104px; color: #fff; }}
</style>
</head>
<body>
  <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="720" data-height="1280" data-fps="24">
    <canvas id="gl" width="720" height="1280"></canvas>
    <div id="flash"></div>
{chr(10).join(caps)}
    <audio id="mix" class="clip" src="assets/mix.wav" data-start="0" data-duration="{total}" data-track-index="2"></audio>
  </div>
  <script>window.SEGS = {segs_js};</script>
  <script type="module" src="scene.js"></script>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(tweens)}
    window.__timelines = window.__timelines || {{}};
    window.__timelines["main"] = tl;
  </script>
</body>
</html>
"""
open("index.html", "w").write(out)
print("index.html:", n, "Wörter,", total, "s")
