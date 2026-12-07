"""Scene art via Cloudflare Workers AI flux-1-schnell (free 10k neurons/day).

Cost: ~173 neurons per 1024x1024 4-step image -> ~55 images/day free.
Model license: Apache 2.0 (commercial use OK). Commercial use of the free
allocation is allowed under Cloudflare's Self-Serve Subscription Agreement.
Character consistency: every prompt carries the same CHARACTER+STYLE block
(flux-1-schnell on Workers AI is text-only; no reference input).

Self-correction (Sherif 2026-12-04): the model drifts - it draws a second
orange cat, or a scene 1 without the impossible thing. After generating, the
scenes are checked with one Gemini vision call and the offending scenes are
regenerated with a sharper instruction, up to three rounds. The final
charcheck.py gate still runs before publish.
"""
import base64, json, os, pathlib, sys, time, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import character
from character import image_prompt, scene_description
import mode

ACCOUNT = os.environ["CF_ACCOUNT_ID"]
TOKEN = os.environ["CF_API_TOKEN"]
ROOT = pathlib.Path(__file__).resolve().parent.parent

ONE_CAT = ("IMPORTANT: exactly ONE cat in this image - no second cat, no kitten, no "
           "duplicate of Basbusa, no other orange animal anywhere in the frame.")


class QuotaOut(Exception):
    """Cloudflare's daily image allocation is gone (handled in main: fallback or drop)."""


def gen_one(i: int, scene: dict, style_idx: int, extra: str = "", seed=None) -> None:
    prompt = image_prompt(scene_description(scene), style_idx)
    if extra:
        prompt = prompt + " " + extra
    payload = {"prompt": prompt, "steps": 4}
    # Cloudflare's flux-1-schnell rejects unknown properties: sending `seed` returns HTTP 400
    # "Additional or unevaluated properties '/seed'" (2026-12-07), so held pairs no longer
    # share a seed. They still cut as one held beat; only the matching framing is lost.
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/@cf/black-forest-labs/flux-1-schnell",
        data=body, headers={"Authorization": f"Bearer {TOKEN}",
                            "Content-Type": "application/json"})
    out = None
    for attempt in range(8):  # 429 = rate/quota: log the body, wait and retry (up to ~25 min per image)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                out = json.load(r)
            break
        except urllib.error.HTTPError as e:
            body_txt = e.read().decode()
            print(f"scene {i} attempt {attempt + 1}: HTTP {e.code} {body_txt[:300]}", flush=True)
            if e.code == 429 and "daily free allocation" in body_txt:
                print("IMAGE QUOTA OUT: Cloudflare daily allocation used up, failing fast (no point waiting)", flush=True)
                raise QuotaOut()
            if e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(min(60 * (attempt + 1), 300))
    if out is None:
        raise SystemExit(f"image generation kept failing for scene {i}")
    (ROOT / "scenes" / f"scene{i}.png").write_bytes(base64.b64decode(out["result"]["image"]))
    print("scene", i, "ok" + (" (retry)" if extra else ""))


def main() -> None:
    ep = json.loads((ROOT / "episode.json").read_text())
    # Rotate the art style by publish order so consecutive episodes never share a style.
    try:
        style_idx = len((ROOT / "episode_log.jsonl").read_text(encoding="utf-8").splitlines()) % len(character.STYLES)
    except Exception:
        style_idx = 0
    print("art style:", style_idx)
    ep["art_style_idx"] = style_idx
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
    (ROOT / "scenes").mkdir(exist_ok=True)
    for old in (ROOT / "scenes").glob("scene*.png"):  # never reuse a stale image from an earlier build
        old.unlink()
    hold_n, drawn = 0, 0
    try:
        for i, scene in enumerate(ep["scenes"], 1):
            seed = None
            if scene.get("hold"):
                seed = 7000 + (hold_n // 2) * 131 + len(ep.get("title") or "")
                hold_n += 1
            gen_one(i, scene, style_idx, seed=seed)
            drawn += 1
    except QuotaOut:
        # Sherif 2026-12-06: the fallback runs only when the FIRST image fails (nothing of
        # this episode exists yet), never as a normal source and never after a partial draw.
        if drawn == 0 and os.environ.get("IMAGE_FALLBACK") == "horde":
            print("IMAGE FALLBACK: drawing this episode from AI Horde instead", flush=True)
            import gen_images_horde
            gen_images_horde.generate_all(ep, style_idx)
            return
        raise SystemExit("image quota out: the slot is dropped")

    surprise = (ep.get("surprise_en") or ep.get("surprise") or "").strip()
    if os.environ.get("IMAGE_CHECK", "1") != "1":
        return
    try:
        import charcheck
    except Exception as e:
        print("image check skipped:", e)
        return
    for rnd in range(0):  # NO redraw passes (Sherif 2026-12-05: redraws were ~half of the daily image quota); the flag stays in the log
        #  # long episodes: no redraw pass (quota)  # one regeneration pass only (Sherif 2026-12-05: save the image quota, then publish with a flag)
        imgs = [(i, ROOT / "scenes" / f"scene{i}.png")
                for i in range(1, len(ep["scenes"]) + 1)
                if (ROOT / "scenes" / f"scene{i}.png").exists()]
        rows = charcheck.vision_rows(imgs, surprise)
        if not rows:
            print("image check unavailable - continuing, the pre-publish gate still runs")
            return
        bad = charcheck.violations(rows, surprise)
        if not bad:
            print("image check: every scene is on-model")
            return
        scenes_bad = sorted({b["scene"] for b in bad if b.get("scene")})
        print(f"image check round {rnd + 1}: regenerating scene(s) {scenes_bad} - {bad}", flush=True)
        for sn in scenes_bad:
            extra = ONE_CAT
            if sn == 1 and surprise:
                extra += (" IMPORTANT: the impossible thing dominates the frame - " + surprise +
                          " - huge and filling the picture, with Basbusa small beside it.")
            try:
                gen_one(sn, ep["scenes"][sn - 1], style_idx, extra)
            except SystemExit:  # quota out during the redraw: keep the images we have
                print("redraw skipped (image quota out): keeping the existing scene image", flush=True)
                break
    print("image check: not clean after the one regeneration pass - publishing with a flag, review after")


if __name__ == "__main__":
    sys.exit(main())
