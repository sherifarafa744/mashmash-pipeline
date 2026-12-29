"""The thumbnail is a frame from the finished video (main 2026-12-17).

The 17:00 Short's thumbnail showed a crocodile that appears in no video frame. It was not taken
from the video at all: it was the raw square scene still at full height, while the video crops
that still to 9:16 and zooms in, so anything the image model added near the edge lived only on
the thumbnail. Sherif's standing rule (2026-12-04) is that a Short's thumbnail is a strong frame
from the clip, with no text - so the frame now comes from episode_final.mp4 at a moment when no
caption is on screen.
"""
import os, pathlib, shutil, subprocess, sys, tempfile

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

# 8. the real silent-Short caption geometry, measured on the 2026-12-19 15Z build
# captions.chunk_caption_events puts a scene's caption on screen from +0.10s to
# (scene end - crossfade - 0.13s), so the scene is captioned end to end and the only text-free
# moment is the crossfade at the boundary. There is therefore no usable gap: the frame search
# cannot succeed on these Shorts, which is why the matching-crop path exists.
# (scene start, scene duration), crossfade 0.3s
_karnak = [(0.0, 3.2), (2.9, 3.95), (6.55, 3.95), (10.2, 3.95), (13.85, 3.95)]
_ev = [(a + 0.10, a + d - 0.3 - 0.13) for a, d in _karnak]
_g = gt._gaps((10.55, 13.80), _ev)
ok(not any(e - a >= 0.10 for a, e in _g), f"the real caption geometry left a usable gap: {_g}")
ok(not gt._candidates(_g), "a candidate time came out of a window the captions cover end to end")

# 9. a scene with no gap of its own hands over to a clean neighbour, not straight to the still
ok(gt.choose_scene(4, 5, [1, 2, 3, 4, 5], {}, None) == 4,
   "the neighbour path changed which scene is chosen in the first place")

# 10. the matching clean image: the still, at the video's own crop and zoom
if shutil.which("ffmpeg"):
    import assemble as asm
    from PIL import Image as _Image, ImageDraw as _ImageDraw
    tmp2 = tempfile.mkdtemp()
    try:
        def art(path, hue, flip=False):
            im = _Image.new("RGB", (1024, 1024), hue)
            d = _ImageDraw.Draw(im)
            for i in range(7):
                x0 = 90 + i * 55
                box = [x0, 120 + i * 110, 700 - i * 40, 330 + i * 110]
                if flip:  # a different scene: same palette, different picture
                    box = [1024 - box[2], 700 - box[3] + i * 40, 1024 - box[0], 940 - i * 40]
                d.rectangle(box, fill=(240, 150, 40) if i % 2 else (30, 90, 160))
            im.save(path)

        still = __import__("pathlib").Path(os.path.join(tmp2, "scene1.png"))
        other = __import__("pathlib").Path(os.path.join(tmp2, "scene2.png"))
        art(still, (40, 80, 130))
        art(other, (200, 40, 60), flip=True)
        fr = 45  # 1.5s at 30fps
        m = asm.shot_motion({"scenes": [{"shot": "wide"}], "shock_scene": 9}, 1, 0, 1, fr, False, False)
        ok(m["z0"] < m["z1"], f"the fixture motion does not zoom: {m}")
        fc = ("scale=3840:3840:force_original_aspect_ratio=increase,crop=2160:3840,split=1[s0];"
              f"[s0]{asm.zoompan_of(m, fr)}:d={fr}:s=1080x1920:fps=30,format=yuv420p,setsar=1[v]")
        vid = os.path.join(tmp2, "v.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "1.5", "-i", str(still),
                        "-filter_complex", fc, "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast",
                        "-crf", "20", str(vid)], check=True, capture_output=True)
        gt.VIDEO = __import__("pathlib").Path(vid)
        ep = {"scenes": [{}], "scene_starts_s": [0.0], "scene_durs_s": [1.5], "scene_fade": 0.3,
              "scene_motion": [dict(m)]}
        got = gt._clean_match(ep, 1, still)
        ok(got is not None, "the still could not be cropped to the video's own framing")
        if got:
            ref = os.path.join(tmp2, "ref.jpg")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "0.05", "-i", str(vid),
                            "-frames:v", "1", "-q:v", "2", ref], check=True, capture_output=True)
            c = gt._corr(got, __import__("pathlib").Path(ref), box=(0, 0, 1080, 1300))
            ok(c > 0.9, f"the matched crop does not reproduce the video's frame: {c:.2f}")
        # a different scene's still must fail the composition check, so the plain still stands
        wrong = gt._clean_match(ep, 1, other)
        ok(wrong is None, "a still from another scene passed the composition check")
        # an older build with no recorded motion cannot be matched at all
        ok(gt._clean_match({"scenes": [{}], "scene_starts_s": [0.0]}, 1, still) is None,
           "a build with no recorded motion still claimed a match")
    finally:
        gt.VIDEO = __import__("pathlib").Path("episode_final.mp4")
        shutil.rmtree(tmp2, ignore_errors=True)
else:
    print("thumbnail matching crop: ffmpeg absent, end-to-end check skipped")

# main 2026-12-29: the cover must show the episode's new element when the cover check accepts it.
# The 09Z Short's cover was Basbusa's shocked face at a basket with no crocodile in it.
EP_HOOK = {
    "surprise": "تمساح نوبي صغير يركب قلة فخارية في حارة أسوان",
    "scenes": [
        {"caption": "تمساح نوبي صغير على رأس القطة", "shot": "wide",
         "image_prompt": "Visual surprise: a tiny baby crocodile sits on the cat's head"},
        {"caption": "التمساح النوبي الصغير بيمشي جنب السلال", "shot": "detail",
         "image_prompt": "the croc by baskets"},
        {"caption": "بسبوسة وجدت الخرزة", "shot": "over-shoulder", "image_prompt": "Basbusa finds a bead"},
        {"caption": "بسبوسة اكتشفت الغراب", "shot": "reaction", "image_prompt": "Basbusa's shocked face"},
        {"caption": "التمساح يلعب بالخاتم", "shot": "low-angle", "image_prompt": "the croc plays with a ring"},
    ],
}
gt._character_verdicts = lambda: {"1": "unverified: muzzle", "4": "unverified: muzzle"}
ok(gt._hook_scene(EP_HOOK) == 1, f"the marked surprise scene was not the hook: {gt._hook_scene(EP_HOOK)}")
ok(gt._cover_order(EP_HOOK, 4) == [1, 4], f"the new element does not go first: {gt._cover_order(EP_HOOK, 4)}")
ok(gt._cover_order(EP_HOOK, 1) == [1], "the order changed when the old pick was already the hook")

# an off-model scene is never the hook, and the caption overlap takes over
gt._character_verdicts = lambda: {"1": "off-model: eyes=green"}
ok(gt._hook_scene(EP_HOOK) == 2,
   f"an off-model surprise scene was still the hook: {gt._hook_scene(EP_HOOK)}")
ok(gt._cover_order(EP_HOOK, 4) == [2, 4], "the fallback hook scene was not tried first")

# nothing names the new element: no hook, no reordering
gt._character_verdicts = lambda: {}
EP_PLAIN = {"surprise": "بيضة ذهبية لامعة في السوق", "scenes": [
    {"caption": "بسبوسة تمشي في السوق", "shot": "wide", "image_prompt": "Basbusa walks"},
    {"caption": "بسبوسة تنظر", "shot": "reaction", "image_prompt": "Basbusa looks"},
]}
ok(gt._hook_scene(EP_PLAIN) is None, f"a scene with no new element was called the hook: {gt._hook_scene(EP_PLAIN)}")
ok(gt._cover_order(EP_PLAIN, 2) == [2], "the order changed with no new element")

# the veto: the new-element scene is used only when the cover check accepts it
cands = [(__import__("pathlib").Path("/tmp/one.jpg"), 1.0, 9.0)]
NO = [{"frame": 1, "subject": "wide", "face": False, "cover": False}]
YES = [{"frame": 1, "subject": "large", "face": True, "cover": True}]
ok(gt._choose_cover(cands, NO, True) is None, "a rejected new-element frame was used anyway")
ok(gt._choose_cover(cands, None, True) is None, "an unjudged new-element frame was used anyway")
ok(gt._choose_cover(cands, YES, True) == cands[0], "an accepted new-element frame was not used")
ok(gt._choose_cover(cands, NO, False) == cands[0],
   "the old lenient fallback (crispest) stopped working")

# main 2026-12-29: the same new-element rule covers the narrated long, so the long's cover cannot
# be a beat-scene face shot with the episode's hook missing from it.
src = (pathlib.Path(__file__).resolve().parents[1] / "pipeline" / "gen_thumbnail.py").read_text()
ok("_cover_order(ep, idx)" in src,
   "the narrated long does not try the new-element scene before its beat scene")
ok(src.count("only_if_cover=True") >= 2,
   "the new-element scene is not held to the cover check in both paths")

if fails:
    print(f"{len(fails)} thumbnail-frame assertion(s) failed")
    raise SystemExit(1)
print("thumbnail frame: taken from the finished video, from a moment with no caption on screen")