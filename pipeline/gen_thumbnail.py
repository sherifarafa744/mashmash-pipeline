"""Build thumb.jpg: scene 1 frame + big Arabic title, shaped via libass.

drawtext does not shape Arabic; burning a one-line ASS does. Requires the
channel to be phone-verified for thumbnails.set to succeed (upload.py).
"""
import json, pathlib, subprocess, sys, textwrap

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


def _thumbnail_scene(ep: dict, preferred: int) -> int:
    """The preferred scene when it is on-model, else the first on-model non-insert scene.

    main 2026-12-12: the 09Z episode published with two Basbusas in scene 1, the redraw came
    back with two again, and scene 1 is the thumbnail - so the duplicate became the public
    face of the episode. The publish still goes out with its flag; the thumbnail no longer
    uses a scene the character check flagged."""
    n = len(ep.get("scenes") or []) or 5
    verdicts = _character_verdicts()
    if not verdicts:
        return preferred
    if verdicts.get(preferred, "clean") == "clean":
        return preferred
    for s in range(1, n + 1):
        if verdicts.get(s, "clean") == "clean":
            print(f"thumbnail source: scene {s} (scene {preferred} was flagged "
                  f"{verdicts.get(preferred)})", flush=True)
            return s
    print(f"thumbnail source: scene {preferred} (every scene was flagged, {verdicts})", flush=True)
    return preferred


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
        src = ROOT / "scenes" / f"scene{pick}.png"
        if not src.exists():
            src = ROOT / "scenes" / "scene1.png"
        out = ROOT / "thumb.jpg"
        # Warm, saturated, slightly darker background; keep the vertical frame whole.
        _tall_from(src, out)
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
