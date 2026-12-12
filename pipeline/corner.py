"""Find the model's signature in the bottom-right corner of the art (main 2026-12-12).

flux-1-schnell sometimes signs the corner of a frame: the 2026-12-12 18Z scene 7 came back with
"BieHib" in the corner, the 16:9 thumbnail was built from the full square frame, and the signature
went out on the public thumbnail. The frames and the vertical thumbnail were already safe, because
both take the 9:16 window that cuts the outer 22% of the square's width; the 16:9 copy did not.

Nothing here needs PIL: the corner is read as raw gray pixels through ffmpeg, which the build
already requires for assemble and gen_thumbnail.
"""
import json, subprocess

CORNER_W, CORNER_H = 0.25, 0.18     # the box checked, as a fraction of width and height
BRIGHT = 200                        # a signature is near-white on cartoon art
MIN_BRIGHT, MIN_FRAC = 120, 0.0025  # calibrated on the 2026-12-12 18Z art: signed 174-642 px,
                                    # clean 0 px


def _dims(path: str):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    return int(s["width"]), int(s["height"])


def corner_bright(path: str):
    """(bright pixel count, fraction) in the bottom-right box."""
    W, H = _dims(path)
    w, h = max(2, int(W * CORNER_W)), max(2, int(H * CORNER_H))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf",
                          f"crop={w}:{h}:{W - w}:{H - h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw)
    c = sum(1 for b in raw if b > BRIGHT)
    return c, (c / n if n else 0.0)


def corner_has_watermark(path: str) -> bool:
    c, frac = corner_bright(path)
    return c >= MIN_BRIGHT and frac >= MIN_FRAC
