"""Build thumb.jpg: scene 1 frame + big Arabic title, shaped via libass.

drawtext does not shape Arabic; burning a one-line ASS does. Requires the
channel to be phone-verified for thumbnails.set to succeed (upload.py).
"""
import json, os, pathlib, re, subprocess, sys, textwrap

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONTDIR = "/usr/share/fonts/truetype/noto"

def _character_verdicts() -> dict:
    """scene number -> verdict, from the bounded redraw in gen_images (main 2026-12-12).

    Empty when this build recorded none (vision unavailable, or an older build)."""
    try:
        st = json.loads((ROOT / "scenes" / "character_state.json").read_text(encoding="utf-8"))
        return {int(k): str(v) for k, v in (st.get("verdicts") or {}).items()}
    except Exception:
        return {}


def _style_ok_scenes(ep: dict, want=None):
    """Scenes the character check left clean, so a neighbour is never a flagged one."""
    n = len(ep.get("scenes") or []) or 5
    verdicts = _character_verdicts()
    clean = [s for s in range(1, n + 1) if verdicts.get(s, "clean") == "clean"]
    if clean:
        return clean
    # main 2026-12-23: when no scene came back fully clean this fallback used to hand back every
    # scene, detail inserts included, and the long's cover became a burlap mat with claw marks -
    # no Basbusa in it at all. A character scene always beats an object insert as the cover.
    character = [s for s in range(1, n + 1) if verdicts.get(s, "detail") != "detail"]
    return character or list(range(1, n + 1))


def _style_labels() -> dict:
    """scene number -> style label from this build's style check, {} when it did not run."""
    try:
        st = json.loads((ROOT / "scenes" / "style_state.json").read_text(encoding="utf-8"))
        return {int(k): str(v) for k, v in (st.get("labels") or {}).items()}
    except Exception:
        return {}


def choose_scene(preferred: int, n: int, clean, labels: dict, want):
    """Which scene the thumbnail comes from (main 2026-12-17).

    The 17:00 Short's public face was the one scene drawn in a look the episode's own style check
    had flagged, because the picker only knew about character verdicts. A thumbnail is the
    channel's face, so the intended style is now a preference among the scenes that are
    character-clean: `clean` first, then a scene that reads `want`, then the preferred beat scene.

    Style is a preference, never a reason to prefer a raw still: when the label is missing or
    uncertain this returns a scene number like any other, and the caller still takes a verified
    frame from the finished video."""
    cands = [s for s in clean if 1 <= s <= n] or list(range(1, n + 1))
    if want and labels:
        on_style = [s for s in cands if labels.get(s) == want]
        if on_style:
            return preferred if preferred in on_style else on_style[0]
    return preferred if preferred in cands else cands[0]


def _off_model_scenes(ep) -> set:
    """Scenes the character check called off-model: they never become the cover."""
    out = set()
    for s, v in (_character_verdicts() or {}).items():
        if not str(v or "").strip().lower().startswith("off-model"):
            continue
        try:
            out.add(int(s))
        except (TypeError, ValueError):
            continue
    return out


def _hook_scene(ep):
    """The scene that shows the episode's new element, or None (main 2026-12-29).

    The 09Z Short's cover was Basbusa's shocked face at a basket with no crocodile in it, while
    the crocodile was the whole hook. The script marks the scene it writes as the visual surprise
    ("Visual surprise: ... THE FRAME MUST CLEARLY SHOW"), and when it does not, the scene whose
    caption shares the most words with the surprise sentence wins. Two shared words are the floor,
    and a scene the character check called off-model is never the hook.
    """
    scenes = ep.get("scenes") or []
    if not scenes:
        return None
    off = _off_model_scenes(ep)
    marked = [i for i, sc in enumerate(scenes, 1)
              if "visual surprise" in str((sc or {}).get("image_prompt") or "").lower()]
    marked = [i for i in marked if i not in off]
    if marked:
        return marked[0]
    words = {w for w in re.findall(r"[\w\u0600-\u06FF]{3,}", str(ep.get("surprise") or ""))}
    if not words:
        return None
    best, best_score = None, 0
    for i, sc in enumerate(scenes, 1):
        if i in off:
            continue
        text = (str((sc or {}).get("caption") or "") + " "
                + str((sc or {}).get("image_prompt") or ""))
        score = sum(1 for w in words if w in text)
        if score > best_score:
            best, best_score = i, score
    return best if best_score >= 2 else None


def _cover_order(ep, preferred: int) -> list:
    """Scenes to try for the cover, in order: the new element first, then the old pick.

    main 2026-12-29 (main's decision, case a): a scene that shows the episode's new element beats
    a face shot that does not - but the vision cover check keeps its veto, so if the hook scene
    reads "small" or not-a-cover, main() falls back to the old pick.
    """
    hook = _hook_scene(ep)
    if hook and hook != preferred:
        return [hook, preferred]
    return [preferred]


def _thumbnail_scene(ep: dict, preferred: int) -> int:
    """The preferred scene when it is on-model, else the first on-model non-insert scene.

    main 2026-12-12: the 09Z episode published with two Basbusas in scene 1, the redraw came
    back with two again, and scene 1 is the thumbnail - so the duplicate became the public
    face of the episode. The publish still goes out with its flag; the thumbnail no longer
    uses a scene the character check flagged."""
    n = len(ep.get("scenes") or []) or 5
    verdicts = _character_verdicts()
    # main 2026-12-27: the 18Z long's cover came from the scene the character check had already
    # flagged "off-model: eyes=green", so the episode's public face carried the wrong eyes. A scene
    # with a named character defect never becomes the cover; a scene the check could not verify is
    # allowed, because an unverified scene is the normal case on a written-design build.
    off = {s for s, v in verdicts.items()
           if str(v or "").strip().lower().startswith("off-model")}
    clean = [s for s in range(1, n + 1) if verdicts.get(s, "clean") == "clean"]
    allowed = [s for s in range(1, n + 1) if s not in off] or list(range(1, n + 1))
    if preferred in off:
        print(f"thumbnail source: scene {preferred} is off-model ({verdicts.get(preferred)}) - "
              f"it cannot be the cover", flush=True)
        preferred = (clean or allowed)[0]
    want = None
    try:
        import stylecheck
        idx = ep.get("art_style_idx")
        want = stylecheck.intended_label(int(idx)) if idx is not None else None
    except Exception:
        want = None
    labels = _style_labels()
    # main 2026-12-27: a cover has to read on a phone. Among the on-model scenes, a face shot
    # (close-up, reaction) makes a cover and a wide shot does not - the 09Z Short's cover was a
    # wide scene with Basbusa as a speck in the desert.
    shots = {i: (sc.get("shot") or "").strip().lower()
             for i, sc in enumerate(ep.get("scenes") or [], 1)}
    pool = clean or allowed
    faces = [s for s in pool if shots.get(s) in ("close-up", "reaction")]
    if faces:
        if shots.get(preferred) not in ("close-up", "reaction"):
            print(f"thumbnail source: scene {faces[0]} is a face shot (scene {preferred} is "
                  f"{shots.get(preferred) or 'unknown'}, which does not read as a cover)",
                  flush=True)
            preferred = faces[0]
        pool = faces
    pick = choose_scene(preferred, n, pool, labels, want)
    if want and labels.get(pick) == want:
        print(f"thumbnail source: scene {pick} reads {want}, the episode's intended style "
              f"(preferred {preferred}, labels {labels})", flush=True)
    elif verdicts and verdicts.get(preferred, "clean") != "clean":
        print(f"thumbnail source: scene {pick} (scene {preferred} was flagged "
              f"{verdicts.get(preferred)})", flush=True)
    return pick


ASS = ROOT / "episode.ass"
VIDEO = ROOT / "episode_final.mp4"


def _secs(t: str) -> float:
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _event_times(ass_path: pathlib.Path):
    """[(start, end)] for every Dialogue line in the episode's subtitle file."""
    out = []
    try:
        text = ass_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return out
    for line in text.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        if len(parts) < 10:
            continue
        try:
            out.append((_secs(parts[1].strip()), _secs(parts[2].strip())))
        except Exception:
            continue
    return out


def _gaps(window, events, margin: float = 0.06):
    """The parts of `window` with no text on screen.

    main 2026-12-17: a frame from the finished video is the only honest source for a thumbnail -
    the 17:00 Short's thumbnail showed a crocodile that is in no video frame, because the
    thumbnail was the raw square still at full height while the video crops it to 9:16 and then
    zooms in. Taking a real frame fixes that, but a real frame also carries the burned caption,
    and Sherif asked on 2026-12-04 for no text on Shorts thumbnails. So the frame is taken from
    a moment when nothing is on screen."""
    a, b = window
    busy = sorted((max(a, s), min(b, e)) for s, e in events if e > a and s < b)
    free, cur = [], a
    for s, e in busy:
        if s - cur > 0.05:
            free.append((cur, min(s - margin, b)))
        cur = max(cur, e + margin)
    if b - cur > 0.05:
        free.append((cur, b))
    return [(s, e) for s, e in free if e - s >= 0.10]


# main 2026-12-27: a caption-free window narrower than this is the crossfade at a scene boundary,
# not a clean beat: its middle is a blend of two frames. When there is no such moment the caller
# takes the scene still, which carries no caption at all, instead of cropping the text off a frame.
MIN_GAP = 0.45


def _candidates(gaps, n: int = 8):
    """Sample times: the middle of the widest clean gaps, so the frame is not mid-crossfade."""
    wide = [(a, b) for a, b in gaps if (b - a) >= MIN_GAP]
    ordered = sorted(wide, key=lambda g: -(g[1] - g[0]))[:n]
    if gaps and not wide:
        print("thumbnail: every caption-free gap is a crossfade; no clean frame in this window",
              flush=True)
    return sorted((a + b) / 2.0 for a, b in ordered)


def _sharpness(path: pathlib.Path) -> float:
    """Edge energy on a small grey copy: crisp frame high, soft or blurred frame low."""
    from PIL import Image, ImageFilter, ImageStat
    im = Image.open(path).convert("L").resize((270, 480))
    return float(ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES)).var[0])


def _exposed(path: pathlib.Path) -> bool:
    """Reject a black, blown-out or blank frame - a crossfade end or a flash."""
    from PIL import Image, ImageStat
    im = Image.open(path).convert("L").resize((90, 160))
    mean, sd = ImageStat.Stat(im).mean[0], ImageStat.Stat(im).stddev[0]
    return 25.0 <= mean <= 232.0 and sd >= 12.0


COVER_PROMPT = """You choose the cover frame of a vertical cartoon Short that people see on a
phone, small, in a feed. For EACH image answer:
1. subject: how much of the frame the main character fills - "large" (a face or the body fills most
   of it), "medium" (a clear share), "small" (a speck in a wide scene).
2. face: true only if the character's face is clearly visible and readable at a glance.
3. cover: true only if this frame works as a phone cover - the character large and central, the
   face readable when the picture is the size of a thumbnail, nothing important cut off.
Judge only the picture. Reply STRICT JSON only, one entry per image in the order given:
[{"frame": 1, "subject": "large", "face": true, "cover": true}, ...]"""


def _cover_scores(paths):
    """Per-frame cover verdicts from the vision model, or None when it cannot answer.

    main 2026-12-27: the picker scored sharpness and exposure only, so a clean wide shot beat a
    close-up and the 09Z Short's cover showed Basbusa as a speck in the desert - unreadable at
    hqdefault size on a phone. Size and a readable face are what make a cover work.
    """
    if not paths:
        return None
    import base64
    import charcheck
    parts = [{"text": COVER_PROMPT}]
    for k, p in enumerate(paths, 1):
        parts.append({"text": f"frame {k}:"})
        try:
            parts.append({"inline_data": {"mime_type": "image/jpeg",
                                          "data": base64.b64encode(p.read_bytes()).decode()}})
        except OSError:
            return None
    for model in charcheck.MODELS:
        try:
            text = charcheck.ask(model, parts)
            out = json.loads(text[text.find("["): text.rfind("]") + 1])
            if isinstance(out, list) and out:
                return out
        except Exception as e:
            print(f"thumbnail cover check: {model} failed: {e}", flush=True)
    return None


def _choose_cover(cands, rows, only_if_cover: bool = False):
    """(path, time, score) of the frame to use as the cover.

    cands: [(path, time, sharpness)] crispest first. rows: the vision verdicts, or None. A frame
    the model calls small, faceless or not-a-cover is used only when nothing better exists, and
    then the crispest one wins, which is the old behaviour. only_if_cover=True is the strict mode
    the new-element scene is held to (main 2026-12-29): no verdict, or no frame the model accepts,
    means None, so the caller keeps its old pick.
    """
    if not cands:
        return None
    if only_if_cover and not rows:
        print("thumbnail: no cover verdict for the new-element scene, so it is not used", flush=True)
        return None
    if rows:
        by_index = {}
        for r in rows:
            if isinstance(r, dict):
                try:
                    by_index[int(r.get("frame"))] = r
                except Exception:
                    continue
        for k, c in enumerate(cands, 1):
            r = by_index.get(k) or {}
            if r.get("cover") is True and str(r.get("subject", "")).lower() != "small":
                print(f"thumbnail: cover check picked candidate {k} of {len(cands)} "
                      f"({str(r.get('subject'))})", flush=True)
                return c
        if only_if_cover:
            return None
        print("thumbnail: no candidate reads as a phone cover; taking the crispest", flush=True)
    return cands[0]


def _best_frame(video: pathlib.Path, window, events, tag: str = "thumb",
                only_if_cover: bool = False):
    """(path, time, score) of the frame to use: crisp, well exposed, and readable as a cover."""
    times = _candidates(_gaps(window, events))
    if not times:
        return None
    cands = []
    for k, t in enumerate(times):
        out = pathlib.Path(f"/tmp/{tag}_cand{k}.jpg")
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
                            "-frames:v", "1", "-q:v", "2", str(out)],
                           check=False, capture_output=True)
        if r.returncode != 0 or not out.exists():
            continue
        if not _exposed(out):
            continue
        cands.append((out, t, _sharpness(out)))
    cands.sort(key=lambda c: -c[2])
    if not cands:
        return None
    rows = None
    if os.environ.get("THUMB_COVER_CHECK", "1") != "0" and len(cands) > 1:
        rows = _cover_scores([c[0] for c in cands[:4]])
    return _choose_cover(cands[:4] if rows else cands, rows, only_if_cover)


def _scene_window(ep: dict, pick: int, dur: float):
    """(start, end) of scene `pick` in the finished video, minus the crossfade edges."""
    starts = ep.get("scene_starts_s")
    durs = ep.get("scene_durs_s")
    n = len(ep.get("scenes") or []) or 5
    if isinstance(starts, list) and isinstance(durs, list) and len(starts) >= pick and len(durs) >= pick:
        a = float(starts[pick - 1])
        b = a + float(durs[pick - 1])
    else:
        # Older builds record no timings: divide the video evenly and say so.
        if not dur:
            return None
        a, b = dur * (pick - 1) / n, dur * pick / n
        print("thumbnail: no scene timings in episode.json, dividing the video evenly", flush=True)
    a, b = max(0.0, a + 0.35), max(a + 0.5, b - 0.35)
    return (a, min(b, dur or b))


def _video_duration(video: pathlib.Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    try:
        return float((r.stdout or "").strip())
    except Exception:
        return 0.0


def _frame_source(ep: dict, pick: int, neighbours=None, only_if_cover: bool = False):
    """The finished video's frame for scene `pick`, or None when it cannot be had.

    main 2026-12-18: when the chosen scene has no caption-free moment, try its neighbours before
    falling back to a raw still - a nearby scene with a gap still gives a frame the viewer
    actually sees. Bounded at three scenes, no extra generation."""
    if not VIDEO.exists():
        print("thumbnail: no finished video to take a frame from, using the scene image", flush=True)
        return None
    dur = _video_duration(VIDEO)
    events = _event_times(ASS)
    order = [pick] + [s for s in (neighbours or []) if s != pick][:2]
    for sn in order:
        win = _scene_window(ep, sn, dur)
        if not win:
            continue
        got = _best_frame(VIDEO, win, events, tag=f"thumb{sn}", only_if_cover=only_if_cover)
        if got:
            path, t, sc = got
            print(f"thumbnail frame: scene {sn} at {t:.2f}s of the finished video "
                  f"(edge {sc:.0f})", flush=True)
            if sn != pick:
                print(f"thumbnail: scene {pick} had no caption-free moment, took scene {sn} "
                      f"instead", flush=True)
            return path
        print(f"thumbnail: no caption-free frame in scene {sn} "
              f"({win[0]:.1f}-{win[1]:.1f}s)", flush=True)
    print("thumbnail: no caption-free frame in the scenes tried, using the scene image", flush=True)
    return None


def _corr(p1: pathlib.Path, p2: pathlib.Path, box=None) -> float:
    """How alike two pictures are, 0-1, on a coarse colour copy: the composition check.

    Colour, not grey: two scenes of the same character in the same street are laid out alike, and a
    grey comparison passes them. The channel values are what separates the right scene from the
    wrong one."""
    from PIL import Image
    vals = []
    for p in (p1, p2):
        im = Image.open(p).convert("RGB")
        if box:
            im = im.crop(box)
        vals.append([v for px in im.resize((24, 24)).getdata() for v in px])
    a, b = vals
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = sum((x - ma) ** 2 for x in a) ** 0.5
    db = sum((y - mb) ** 2 for y in b) ** 0.5
    return num / (da * db) if da and db else 0.0


def _clean_match(ep: dict, pick: int, still: pathlib.Path, want_corr: float = 0.55):
    """The scene's own still, cropped and zoomed the way the video crops and zooms it.

    main 2026-12-19: a silent Short captions every scene from +0.10s to its last frame, so the
    only caption-free moment in the finished video is the crossfade at the scene boundary. No
    frame is both text-free and unblended, the frame search finds nothing, and the cover falls
    back to the raw square still - which shows more than the video ever does. This reproduces the
    video's own crop and zoom for the first moment the scene is fully itself, from the still the
    image model drew: no generation, no text, the composition the viewer sees. It is labelled a
    matching clean image, never a frame from the mp4, and it is used only when the composition
    check against the video at that same moment passes - otherwise the plain still stands."""
    motions = ep.get("scene_motion")
    if not isinstance(motions, list) or len(motions) < pick or not motions[pick - 1]:
        print("thumbnail: no recorded motion for scene", pick, "- cannot match the video crop", flush=True)
        return None
    starts = ep.get("scene_starts_s")
    if not (isinstance(starts, list) and len(starts) >= pick) or not VIDEO.exists() or not still.exists():
        return None
    m = motions[pick - 1]
    fr = int(m.get("frames") or 0)
    if fr < 2:
        return None
    fade = float(ep.get("scene_fade") or 0.3)
    rel = 0.05 if pick == 1 else fade + 0.02   # first moment the scene is fully itself
    start = float(starts[pick - 1])
    n = max(0, min(fr - 1, int(round(rel * 30))))
    z = float(m["z0"]) + (float(m["z1"]) - float(m["z0"])) * n / (fr - 1)
    frac = n / (fr - 1) if m.get("pan") == "ltr" else 1 - n / (fr - 1)
    w, h = max(2, int(round(2160 / z))), max(2, int(round(3840 / z)))
    x = int(round((2160 - w) * frac)) if m.get("pan") else (2160 - w) // 2
    y = (3840 - h) // 2
    out = pathlib.Path("/tmp/thumb_match.jpg")
    vf = (f"scale=3840:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
          f"crop={w}:{h}:{x}:{y},scale=1080:1920")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(still), "-vf", vf,
                        "-frames:v", "1", "-q:v", "2", str(out)], capture_output=True)
    if r.returncode != 0 or not out.exists():
        print("thumbnail: could not reproduce the video crop from the still", flush=True)
        return None
    ref = pathlib.Path("/tmp/thumb_ref.jpg")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start + rel:.3f}", "-i", str(VIDEO),
                        "-frames:v", "1", "-q:v", "2", str(ref)], capture_output=True)
    if r.returncode != 0 or not ref.exists():
        print("thumbnail: no video frame to check the matched crop against", flush=True)
        return None
    c = _corr(out, ref, box=(0, 0, 1080, 1300))  # above the caption band, which the still must not carry
    if c < want_corr:
        print(f"thumbnail: the matched crop does not match the video (composition {c:.2f} "
              f"< {want_corr}), using the scene image", flush=True)
        return None
    print(f"thumbnail: matching clean image - scene {pick}'s still at the video's own crop and "
          f"zoom for {start + rel:.2f}s (composition {c:.2f}), not a frame from the final mp4", flush=True)
    return out


def _tall_from(src: pathlib.Path, out: pathlib.Path, keep: float = 1.0) -> None:
    """The vertical thumbnail: the 9:16 window of the art, warm and slightly darker.

    keep < 1 narrows the window for the corner-watermark retry (main 2026-12-12)."""
    cw = max(2, int(1080 * keep))
    vf = (f"scale=-1:1920,crop={cw}:1920:{(1920 - cw) // 2}:0,scale=1080:1920,"
          "eq=saturation=1.2:contrast=1.06")
    for q in (3, 5, 8, 12):  # thumbnails.set limit is 2 MB
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", vf,
                        "-frames:v", "1", "-q:v", str(q), str(out)], check=True)
        if out.stat().st_size < 1_900_000:
            break


def _wide_from(src: pathlib.Path, out: pathlib.Path, keep: float = 1.0) -> None:
    """The 16:9 thumbnail: the same 9:16 window the episode shows, the art blurred behind itself.

    main 2026-12-12: this used to take the whole square frame, so the corner the image model
    sometimes signs went out on the public thumbnail. The 9:16 window cuts the outer 22% of the
    square's width, which is where that signature sits. keep < 1 narrows the window for the
    retry when the corner check still finds something."""
    cw = max(2, int(1080 * keep))
    vf = (f"[0:v]scale=-1:1920,crop={cw}:1920:{(1920 - cw) // 2}:0,scale=1080:1920,"
          "split=2[v1][v2];"
          "[v1]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
          "gblur=sigma=30,eq=brightness=-0.10:saturation=0.9[bg];"
          "[v2]scale=-1:720[fg];[bg][fg]overlay=(W-w)/2:0")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", vf,
                    "-frames:v", "1", "-q:v", "3", str(out)], check=True)


def _check_corner(path: pathlib.Path, rebuild=None) -> None:
    """Say whether the bottom-right corner is clean, and rebuild once through `rebuild` (a
    narrower window) when it is not (main 2026-12-12). Never fails a build."""
    try:
        import corner
        signed = corner.corner_has_watermark(str(path))
    except Exception as e:
        print("corner check skipped:", e, flush=True)
        return
    if not signed:
        print("corner check:", path.name, "bottom-right corner clean", flush=True)
        return
    print("corner check:", path.name, "WATERMARK in the bottom-right corner", flush=True)
    if rebuild is None:
        return
    rebuild()
    try:
        still = corner.corner_has_watermark(str(path))
    except Exception:
        still = True
    print("corner check:", path.name,
          "still signed after the narrower window" if still else
          "clean after the narrower window", flush=True)


def _shows_basbusa(path: pathlib.Path):
    """True/False from one vision call: is Basbusa clearly in this picture? None when unavailable.

    main 2026-12-23, from the 18Z cover: a burlap mat with claw marks, no cat in it at all. The
    cover is the channel's face, so it has to show her - her face or her body, big enough to
    recognise. A paw at the edge or a blurred corner does not count, and neither does an object
    still. An outage returns None and never blocks the build."""
    try:
        import base64
        import charcheck
        parts = [{"text": "Is the cartoon cat Basbusa clearly in this picture? She is a small "
                          "orange/ginger cat with a blue scarf. Count her only if her face or her "
                          "body is clearly visible and recognisable; a paw, a tail tip, a blurred "
                          "corner or a picture of an object alone is a NO. Answer STRICT JSON "
                          'only: {"basbusa": true or false, "why": "a few words"}'},
                 {"inline_data": {"mime_type": "image/png",
                                  "data": base64.b64encode(path.read_bytes()).decode()}}]
        for model in charcheck.MODELS:
            for _try in range(2):
                try:
                    txt = charcheck.ask(model, parts)
                    d = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
                    print(f"thumbnail check: basbusa={d.get('basbusa')} ({d.get('why')})",
                          flush=True)
                    return bool(d.get("basbusa"))
                except Exception:
                    continue
    except Exception as e:
        print("thumbnail check skipped:", e, flush=True)
    return None


def main() -> None:
    ep = json.loads((ROOT / "episode.json").read_text())
    # Thumbnail frame: the shock-beat scene (clear single moment), else scene 2. Scene 1 is
    # a busy opening (danger plus several characters) and read as confusing.
    n = len(ep.get("scenes", [])) or 5
    idx = ep.get("beat_scene")
    idx = idx if isinstance(idx, int) and 2 <= idx <= n else min(2, n)
    idx = _thumbnail_scene(ep, idx)
    scene1 = ROOT / "scenes" / f"scene{idx}.png"
    if not scene1.exists():
        scene1 = ROOT / "scenes" / "scene1.png"
    import re
    if ep.get("standalone") or ep.get("silent"):
        # Sherif 2026-12-04: no text on Shorts thumbnails. The thumbnail is a strong frame
        # from the clip itself. Scene 1 is the surprise by format (impossible thing large,
        # Basbusa in the shot), so it is the default; beat_scene can override it.
        n = len(ep.get("scenes", [])) or 5
        pick = ep.get("beat_scene")
        pick = pick if isinstance(pick, int) and 1 <= pick <= n else 1
        pick = _thumbnail_scene(ep, pick)
        still = ROOT / "scenes" / f"scene{pick}.png"
        if not still.exists():
            still = ROOT / "scenes" / "scene1.png"
        _nb = sorted((s for s in _style_ok_scenes(ep) if s != pick), key=lambda s: abs(s - pick))
        # main 2026-12-29: the scene showing the episode's new element goes first, and only a
        # frame the cover check accepts may stand for it - otherwise the old pick is kept.
        hook = _cover_order(ep, pick)[0]
        src = None
        if hook != pick:
            _nb_h = sorted((s for s in _style_ok_scenes(ep) if s != hook),
                           key=lambda s: abs(s - hook))
            got = _frame_source(ep, hook, _nb_h, only_if_cover=True)
            if got:
                print(f"thumbnail: scene {hook} shows the episode's new element - it is the cover "
                      f"(the old pick was scene {pick})", flush=True)
                pick, src = hook, got
                still = ROOT / "scenes" / f"scene{pick}.png"
                if not still.exists():
                    still = ROOT / "scenes" / "scene1.png"
            else:
                print(f"thumbnail: scene {hook} (the new element) did not pass the cover check - "
                      f"keeping scene {pick}", flush=True)
        # A real frame first; when the video has none that is text-free and unblended, the same
        # scene at the video's own crop and zoom; and the plain still only if that check fails.
        if src is None:
            src = _frame_source(ep, pick, _nb) or _clean_match(ep, pick, still) or still
        out = ROOT / "thumb.jpg"
        # Warm, saturated, slightly darker background; keep the vertical frame whole.
        _tall_from(src, out)
        # main 2026-12-23: a cover with no Basbusa in it is not a cover for this channel.
        if _shows_basbusa(out) is False:
            alt = ROOT / "scenes" / "scene1.png"
            if alt.exists() and alt != src:
                print("thumbnail: the chosen frame shows no Basbusa, using scene 1", flush=True)
                src, still = alt, alt
                _tall_from(src, out)
            else:
                print("thumbnail: the chosen frame shows no Basbusa and scene 1 is not available",
                      flush=True)
        print(f"thumbnail (no text, scene {pick}):", out, out.stat().st_size, "bytes")
        # main 2026-12-11: thumbnails.set wants 16:9, and a bare vertical still letterboxed by
        # YouTube is what the channel had been showing. This copy blurs the art behind itself so
        # the thumbnail reads as a designed frame, with no captions in it.
        _check_corner(out, rebuild=lambda: _tall_from(src, out, keep=0.82))
        wide = ROOT / "thumb16x9.jpg"
        _wide_from(src, wide)
        print("thumbnail 16:9:", wide, wide.stat().st_size, "bytes")
        _check_corner(wide, rebuild=lambda: _wide_from(src, wide, keep=0.82))
        return
    # Long-slot thumbnail: same grounding as the Shorts path - a real frame from the finished
    # video, so the thumbnail cannot show something the viewer never sees.
    still_idx = scene1
    # main 2026-12-29: the new-element rule reaches the narrated long too. The scene that shows
    # the episode's new element is tried first, and only a frame the cover check accepts may
    # stand for it; otherwise the beat-scene pick is kept exactly as before.
    picked = None
    hook = _cover_order(ep, idx)[0]
    if hook != idx:
        _nb_h = sorted((s for s in _style_ok_scenes(ep) if s != hook), key=lambda s: abs(s - hook))
        picked = _frame_source(ep, hook, _nb_h, only_if_cover=True)
        if picked:
            print(f"thumbnail: scene {hook} shows the episode's new element - it is the cover "
                  f"(the old pick was scene {idx})", flush=True)
        else:
            print(f"thumbnail: scene {hook} (the new element) did not pass the cover check - "
                  f"keeping scene {idx}", flush=True)
    scene1 = picked or _frame_source(ep, idx, sorted((s for s in _style_ok_scenes(ep) if s != idx),
                                                    key=lambda s: abs(s - idx))) or still_idx
    if _shows_basbusa(scene1) is False:
        alt = ROOT / "scenes" / "scene1.png"
        if alt.exists():
            print("thumbnail: the chosen frame shows no Basbusa, using scene 1", flush=True)
            scene1 = alt
    # Emoji render as tofu boxes in Noto Naskh Arabic - strip them from the burned title.
    title = re.sub(r"[^0-9A-Za-z\u0600-\u06FF\u0750-\u077F\s?!.،:؛\-]", "", ep["title"].replace(" | بسبوسة", "")).strip()
    ass = ROOT / "thumb.ass"
    ass.write_text("\n".join([
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1280", "PlayResY: 720", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Noto Naskh Arabic,64,&H0000FFFF,&H000000FF,&H00141414,&H96000000,0,0,0,0,100,100,0,0,1,5,1,2,60,60,60,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,{title}"]))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "1", "-i", str(scene1),
        "-vf", f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,subtitles={ass}:fontsdir={FONTDIR}",
        "-frames:v", "1", "-q:v", "3", str(ROOT / "thumb.jpg")], check=True)
    print("thumbnail:", ROOT / "thumb.jpg")
    _check_corner(ROOT / "thumb.jpg")

if __name__ == "__main__":
    sys.exit(main())
