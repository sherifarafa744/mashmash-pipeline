"""The thumbnail is a frame from the finished video (main 2026-12-17).

The 17:00 Short's thumbnail showed a crocodile that appears in no video frame. It was not taken
from the video at all: it was the raw square scene still at full height, while the video crops
that still to 9:16 and zooms in, so anything the image model added near the edge lived only on
the thumbnail. Sherif's standing rule (2026-12-04) is that a Short's thumbnail is a strong frame
from the clip, with no text - so the frame now comes from episode_final.mp4 at a moment when no
caption is on screen.
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import gen_thumbnail as gt  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


ASS = """[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 1,0:00:00.00,0:00:02.60,Hook,,0,0,0,,hook line
Dialogue: 0,0:00:04.00,0:00:06.00,CapLineAr,,0,0,0,,,caption
"""

# 1. subtitle times
tmp = tempfile.mkdtemp()
try:
    ap = os.path.join(tmp, "episode.ass")
    open(ap, "w", encoding="utf-8").write(ASS)
    ev = gt._event_times(__import__("pathlib").Path(ap))
    ok(len(ev) == 2, f"subtitle events not parsed: {ev}")
    ok(abs(ev[0][1] - 2.6) < 0.01 and abs(ev[1][0] - 4.0) < 0.01, f"subtitle times wrong: {ev}")

    # 2. caption-free gaps inside a window
    gaps = gt._gaps((0.0, 10.0), ev)
    ok(all(not (s < 4.0 and e > 6.0) for s, e in gaps), f"a gap overlaps a caption: {gaps}")
    ok(any(abs(s - 2.8) < 0.3 for s, e in gaps), f"no gap right after the hook: {gaps}")
    ok(any(abs(e - 10.0) < 0.01 for s, e in gaps), f"no gap at the tail: {gaps}")

    # 3. candidates sit in the gaps, widest first
    cands = gt._candidates(gaps, n=2)
    ok(len(cands) <= 2 and all(any(a <= t <= b for a, b in gaps) for t in cands),
       f"candidate times are not inside gaps: {cands}")

    # 4. exposure and sharpness screens
    from PIL import Image, ImageFilter
    black = os.path.join(tmp, "black.jpg")
    Image.new("RGB", (108, 192), (0, 0, 0)).save(black)
    ok(not gt._exposed(__import__("pathlib").Path(black)), "a black frame passed the exposure screen")
    checker = Image.new("L", (108, 192))
    px = checker.load()
    for y in range(192):
        for x in range(108):
            px[x, y] = 255 if (x // 8 + y // 8) % 2 else 20
    sharp_p, blur_p = os.path.join(tmp, "sharp.jpg"), os.path.join(tmp, "blur.jpg")
    checker.convert("RGB").save(sharp_p)
    checker.filter(ImageFilter.GaussianBlur(3)).convert("RGB").save(blur_p)
    ok(gt._sharpness(__import__("pathlib").Path(sharp_p)) >
       gt._sharpness(__import__("pathlib").Path(blur_p)) * 1.5,
       "the sharpness screen does not prefer the crisp frame")

    # 5. scene windows from the recorded timings, and the even-division fallback
    ep = {"scenes": [{}, {}, {}], "scene_starts_s": [0.0, 2.0, 4.0], "scene_durs_s": [2.0, 2.0, 2.0]}
    win = gt._scene_window(ep, 2, 6.0)
    ok(win and 1.9 < win[0] < 2.5 and 3.4 < win[1] <= 4.0, f"scene window wrong: {win}")
    win2 = gt._scene_window({"scenes": [{}, {}, {}]}, 2, 6.0)
    ok(win2 and abs(win2[0] - 2.35) < 0.2, f"even-division fallback wrong: {win2}")

    # 6. end to end on a real file: the frame comes from the video, not from a still
    if shutil.which("ffmpeg"):
        red, blue = os.path.join(tmp, "r.png"), os.path.join(tmp, "b.png")

        def painted(path, base, other):
            # a flat colour is rejected by the exposure screen (no texture at all), so paint a
            # few blocks into it the way a real frame carries detail
            im = Image.new("RGB", (1080, 1920), base)
            d = __import__("PIL.ImageDraw", fromlist=["ImageDraw"]).Draw(im)
            for i in range(6):
                d.rectangle([120 + i * 40, 300 + i * 180, 780 - i * 30, 560 + i * 180], fill=other)
            im.save(path)

        painted(red, (200, 30, 30), (240, 200, 60))
        painted(blue, (30, 60, 200), (250, 250, 250))
        vid = os.path.join(tmp, "v.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-loop", "1", "-t", "1.5", "-i", red,
                        "-loop", "1", "-t", "1.5", "-i", blue,
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p",
                        "-r", "30", "-y", vid], check=True, capture_output=True)
        got = gt._best_frame(__import__("pathlib").Path(vid), (1.5, 2.9), [])
        ok(got is not None, "no frame was taken from a clean video")
        if got:
            from PIL import ImageStat
            mean = ImageStat.Stat(Image.open(got[0]).convert("RGB")).mean
            ok(mean[2] > mean[0] + 40, f"the frame came from the wrong part of the video: {mean}")
            ok(1.5 <= got[1] <= 2.9, f"the frame time is outside the window: {got[1]}")
        # a window entirely covered by a caption yields nothing, so the caller falls back
        covered = gt._best_frame(__import__("pathlib").Path(vid), (1.5, 2.9), [(1.0, 3.0)])
        ok(covered is None, f"a caption-covered window still produced a frame: {covered}")
    else:
        print("thumbnail frame: ffmpeg absent, end-to-end check skipped")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# 7. the scene choice: intended style is a preference among character-clean scenes
_split = {1: "cel_3d", 2: "painterly", 3: "photoreal", 4: "flat_cartoon", 5: "cel_3d"}
ok(gt.choose_scene(1, 5, [1, 2, 3, 4, 5], _split, "flat_cartoon") == 4,
   "the picker kept the 3D opening instead of the flat scene")
ok(gt.choose_scene(4, 5, [1, 2, 3, 4, 5], _split, "flat_cartoon") == 4,
   "the preferred scene was replaced even though it already reads the intended style")
ok(gt.choose_scene(1, 5, [2, 3, 4], _split, "flat_cartoon") == 4,
   "a character-flagged preferred scene was not avoided")
ok(gt.choose_scene(1, 5, [1, 2, 3, 4, 5], _split, None) == 1,
   "with no intended style the picker did not keep the beat scene")
ok(gt.choose_scene(1, 5, [1, 2, 3, 4, 5], {}, "flat_cartoon") == 1,
   "with no labels the picker changed the scene on style grounds")
ok(gt.choose_scene(1, 5, [1, 2, 3, 4, 5], {1: "cel_3d", 2: "cel_3d"}, "flat_cartoon") == 1,
   "when no scene reads the intended style the picker did not fall back to the beat scene")
ok(gt.choose_scene(1, 5, [], _split, "flat_cartoon") == 4,
   "with no clean scenes at all the picker did not still prefer the intended style")

# 8. the silent-Short caption geometry that caused the 2026-12-18 fallback
# One caption per scene, on screen from +0.25s to -0.25s of the scene, crossfade 0.3s. The only
# caption-free moment is the sliver between the caption ending and the scene ending, about 0.14s
# long - which the old 0.20s margin rejected and the current 0.06s margin keeps.
# (scene start, scene duration); the caption ends where the scene's crossfade to the next begins
_karnak = [(0.0, 3.2), (2.9, 3.95), (6.55, 3.95), (10.2, 3.95), (13.85, 3.95)]
_ev = [(a + 0.25, a + d - 0.3 - 0.25) for a, d in _karnak] + [(0.0, 2.6)]
_g = gt._gaps((10.55, 13.80), _ev)
ok(any(e - a >= 0.10 for a, e in _g), f"no usable gap in a silent-Short scene window: {_g}")
ok(all(abs(e - 13.80) < 0.2 for a, e in _g), f"the gap is not the sliver at the scene end: {_g}")
ok(gt._candidates(_g), "no candidate time came out of a real silent-Short window")

# 9. a scene with no gap of its own hands over to a clean neighbour, not straight to the still
ok(gt.choose_scene(4, 5, [1, 2, 3, 4, 5], {}, None) == 4,
   "the neighbour path changed which scene is chosen in the first place")

if fails:
    print(f"{len(fails)} thumbnail-frame assertion(s) failed")
    raise SystemExit(1)
print("thumbnail frame: taken from the finished video, from a moment with no caption on screen")