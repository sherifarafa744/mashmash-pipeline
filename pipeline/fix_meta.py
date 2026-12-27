"""Repair the metadata of an already published video: set its thumbnail and put it in the
standalone playlist (main 2026-12-11).

The daily flow now does both on every upload; this exists for videos that went out before that.
Env: VIDEO_ID (required), THUMB (repo-relative path, optional), REEL_URL + SEEK (optional: build
the thumbnail from the published reel when no thumbnail file is committed)."""
import os, pathlib, shutil, subprocess, sys, tempfile, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from upload import access_token, set_thumbnail, add_standalone_to_playlist


def build_from_reel(url: str, seek: float) -> pathlib.Path:
    """A clean 16:9 thumbnail from a published reel: a frame with the caption band cropped off,
    the art blurred behind itself. Used when no thumbnail file is in the repo."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    reel = tmp / "reel.mp4"
    with urllib.request.urlopen(url, timeout=300) as r, open(reel, "wb") as f:
        f.write(r.read())
    frame = tmp / "frame.png"
    # the burned captions sit at about 77% of the frame height, and their top edge reaches up past
    # 0.755: a crop there left a sliver of letters at the bottom of the cover (2026-12-23). 0.70
    # keeps the art and the face and loses the text entirely.
    # main 2026-12-27: in a close-up the caption band sits higher, so 0.70 still left the tops of
    # the letters on the cover built at 13.0s of the 09Z Short. The crop is an input now, so one
    # video can be cut tighter without changing the default for the rest.
    try:
        keep = float((os.environ.get("CROP") or "0.70").strip())
    except ValueError:
        keep = 0.70
    keep = min(0.95, max(0.35, keep))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(seek), "-i", str(reel),
                    "-frames:v", "1", "-vf", f"crop=iw:ih*{keep:.3f}:0:0", str(frame)], check=True)
    wide = ROOT / "thumb16x9.jpg"
    vf = ("[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
          "gblur=sigma=30,eq=brightness=-0.10:saturation=0.9[bg];"
          "[0:v]scale=-1:720[fg];[bg][fg]overlay=(W-w)/2:0")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(frame), "-filter_complex", vf,
                    "-frames:v", "1", "-q:v", "3", str(wide)], check=True)
    print("thumbnail built from the reel at", seek, "s:", wide, wide.stat().st_size, "bytes")
    return wide


def main() -> None:
    vid = (os.environ.get("VIDEO_ID") or "").strip()
    if not vid:
        raise SystemExit("VIDEO_ID is not set")
    rel = (os.environ.get("THUMB") or "").strip() or f"thumbnails/{vid}.jpg"
    src = ROOT / rel
    if src.exists():
        # set_thumbnail looks for thumb16x9.jpg in the repo root, then thumb.jpg
        shutil.copyfile(src, ROOT / "thumb16x9.jpg")
    elif (os.environ.get("REEL_URL") or "").strip():
        build_from_reel(os.environ["REEL_URL"].strip(), float(os.environ.get("SEEK") or 6.0))
    else:
        raise SystemExit(f"no thumbnail: {src} does not exist and REEL_URL is not set")
    tok = access_token()
    set_thumbnail(vid, tok)
    add_standalone_to_playlist(vid, tok)
    print("metadata repaired:", vid)


if __name__ == "__main__":
    main()
