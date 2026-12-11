"""Repair the metadata of an already published video: set its thumbnail and put it in the
standalone playlist (main 2026-12-11).

The daily flow now does both on every upload; this exists for videos that went out before that
and for a re-run that needs to repair one. Env: VIDEO_ID (required), THUMB (repo-relative path,
defaults to thumbnails/<video id>.jpg)."""
import os, pathlib, shutil, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from upload import access_token, set_thumbnail, add_standalone_to_playlist


def main() -> None:
    vid = (os.environ.get("VIDEO_ID") or "").strip()
    if not vid:
        raise SystemExit("VIDEO_ID is not set")
    rel = (os.environ.get("THUMB") or "").strip() or f"thumbnails/{vid}.jpg"
    src = ROOT / rel
    if not src.exists():
        raise SystemExit(f"thumbnail not found: {src}")
    # set_thumbnail looks for thumb16x9.jpg in the repo root, then thumb.jpg
    shutil.copyfile(src, ROOT / "thumb16x9.jpg")
    tok = access_token()
    set_thumbnail(vid, tok)
    add_standalone_to_playlist(vid, tok)
    print("metadata repaired:", vid)


if __name__ == "__main__":
    main()
