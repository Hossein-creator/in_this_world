"""Baut index.html aus timeline.json (Stimme/Timing aus tools/test_video.build_timeline).
Aufruf: python3 gen.py TIMELINE.json
"""
import html, json, shutil, subprocess, sys, os

tl = json.load(open(sys.argv[1]))
segs, total = tl["segs"], round(tl["total"], 3)
os.makedirs("assets", exist_ok=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tl["wav"], "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "44100",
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
        tweens.append(f'      tl.from("#w{n} span", {{ scale: 1.28, duration: 0.09, ease: "back.out(3)" }}, {t0:.3f});')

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
               paint-order: stroke fill; letter-spacing: -0.01em; }}
  .cap.big span {{ font-size: 96px; }}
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
