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
from character import image_prompt, scene_description, SHOTS
import mode

ACCOUNT = os.environ["CF_ACCOUNT_ID"]
TOKEN = os.environ["CF_API_TOKEN"]
ROOT = pathlib.Path(__file__).resolve().parent.parent

ONE_CAT = ("IMPORTANT: exactly ONE cat in this image - no second cat, no kitten, no "
           "duplicate of Basbusa, no other orange animal anywhere in the frame.")


class QuotaOut(Exception):
    """Cloudflare's daily image allocation is gone (handled in main: fallback or drop)."""


def gen_one(i: int, scene: dict, style_idx: int, extra: str = "", seed=None) -> None:
    still = (scene.get("shot") or "").strip().lower() == "detail"
    prompt = image_prompt(scene_description(scene, still=still), style_idx, still=still)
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
    safe_used = False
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
            # main 2026-12-11: the provider's content filter is not a reason to lose a slot (the
            # 18Z build died on one NSFW 400 at scene 4). Retry the scene once with a plain, safe
            # scene prompt, and take what comes back.
            if e.code == 400 and not safe_used and ("NSFW" in body_txt or "8007" in body_txt):
                safe_used = True
                safe_prompt = (SHOTS.get((scene.get("shot") or "").strip().lower(), "") +
                               " Egyptian cartoon scene, flat children's-book illustration, warm colors, "
                               "vertical composition, no text, no watermark").strip()
                print(f"scene {i}: prompt flagged by the image filter, retrying with a plain scene prompt", flush=True)
                req = urllib.request.Request(
                    req.full_url, data=json.dumps({"prompt": safe_prompt, "steps": 4}).encode(),
                    headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
                continue
            if e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(min(60 * (attempt + 1), 300))
    if out is None:
        raise SystemExit(f"image generation kept failing for scene {i}")
    (ROOT / "scenes" / f"scene{i}.png").write_bytes(base64.b64decode(out["result"]["image"]))
    print("scene", i, "ok" + (" (retry)" if extra else ""))


MAX_INSERT_REDRAW = 3
MAX_INSERT_REFRAIM = 3
INSERT_NO_CHARACTER = ("Absolutely no cat, no animal, no character, no person, no hand anywhere "
                       "in this frame: the clue object is the only subject.")
# main 2026-12-10: the negative redraw is not enough - the model drew the cat into inserts 2, 4
# and 7 again with a clean prompt and an explicit "no cat" instruction. Flux largely ignores
# negatives, so the second round reframes the OBJECT positively instead of forbidding the cat.
# The insert carries the clue, and a cat face over it hides the clue.
INSERT_REFRAME = ("A macro product photograph of the object itself: the object fills the frame, "
                  "resting on the surface it belongs to, studio light from the left, crisp texture "
                  "detail, shallow depth of field, plain empty background. The object is the only "
                  "subject in the picture.")


def _inserts_with_a_character_or_person(shots: dict, imgs: list):
    """Scene numbers among the detail inserts whose image is not a clean object still life: a cat
    (orange_cats) or a human hand / person / face (people_or_hands) - main 2026-12-10: a gold hand
    in an insert is the same class of defect as the cat, so the same bounded rounds repair it.
    None when the vision call could not answer (an outage must never cost a slot)."""
    import charcheck
    rows = charcheck.vision_rows(imgs, "")
    if not rows:
        return None
    bad = set()
    for r in rows:
        try:
            sn, n = int(r.get("scene")), int(r.get("orange_cats") or 0)
        except Exception:
            continue
        if shots.get(sn) != "detail":
            continue
        if n > 0 or charcheck.people_in(r) > 0:
            bad.add(sn)
    return sorted(bad)


def insert_fix(ep: dict, style_idx: int) -> None:
    """A detail/prop insert shows the CLUE OBJECT, never a character (Sherif 2026-12-08).

    The character check kept finding a cat inside inserts prompted "no characters". When the
    vision check finds one, redraw ONLY the flagged inserts, once, at most three images, and
    take whatever comes back. Cheapest fix first; the pre-publish charcheck still runs."""
    shots = {i: (sc.get("shot") or "").strip().lower()
             for i, sc in enumerate(ep.get("scenes") or [], 1)}
    inserts = [i for i, s in shots.items() if s == "detail"]
    if not inserts:
        print("insert check: no detail inserts in this episode")
        return
    imgs = [(i, ROOT / "scenes" / f"scene{i}.png") for i in inserts
            if (ROOT / "scenes" / f"scene{i}.png").exists()]
    if not imgs:
        return
    bad = _inserts_with_a_character_or_person(shots, imgs)
    if bad is None:
        print("insert check unavailable - continuing, the pre-publish gate still runs")
        return
    if not bad:
        print("insert check: every detail insert shows the object alone")
        return
    first = bad[:MAX_INSERT_REDRAW]
    if len(bad) > MAX_INSERT_REDRAW:
        print(f"insert check: {len(bad)} inserts are not a clean object still life, redrawing the first {MAX_INSERT_REDRAW}")
    print(f"insert check: redrawing detail insert(s) {first} once, object alone in frame", flush=True)
    for sn in first:
        gen_one(sn, ep["scenes"][sn - 1], style_idx, INSERT_NO_CHARACTER)
        print("insert redrawn:", sn, flush=True)

    # Round 2 (main 2026-12-10): re-check every insert and reframe the ones still carrying a
    # character as a positive object still life. Bounded, best effort, never blocks the slot.
    if os.environ.get("INSERT_REFRAIM", "1") == "0":
        return
    still = _inserts_with_a_character_or_person(shots, imgs)
    if still is None:
        print("insert check round 2 unavailable - continuing, the pre-publish gate still runs")
        return
    if not still:
        print("insert check round 2: the redraws came back clean")
        return
    again = still[:MAX_INSERT_REFRAIM]
    print(f"insert check round 2: {still} still are not clean, reframing {again} as a positive "
          "object still life", flush=True)
    for sn in again:
        gen_one(sn, ep["scenes"][sn - 1], style_idx, INSERT_REFRAME)
        print("insert reframed:", sn, flush=True)


MAX_CHARACTER_REDRAW = 3


def character_fix(ep: dict, style_idx: int) -> None:
    """Every NON-insert scene carries exactly one Basbusa, blue scarf on (Sherif 2026-12-10).

    The still-life block is scoped to detail inserts only (gen_one passes still=True only when
    shot == "detail"), so a normal scene that drops her, drops the scarf, or draws her twice is
    the image model drifting, not the block leaking. Redraw ONLY those scenes, once, at most
    three, and take whatever comes back - the same bounded redraw an insert with a character
    gets. Never blocks the publish: the pre-publish charcheck still runs."""
    import charcheck
    shots = {i: (sc.get("shot") or "").strip().lower()
             for i, sc in enumerate(ep.get("scenes") or [], 1)}
    normal = [i for i, s in shots.items() if s != "detail"]
    imgs = [(i, ROOT / "scenes" / f"scene{i}.png") for i in normal
            if (ROOT / "scenes" / f"scene{i}.png").exists()]
    if not imgs:
        return
    rows = charcheck.vision_rows(imgs, "")
    if not rows:
        print("character check unavailable - continuing, the pre-publish gate still runs")
        return
    problems = {}
    for r in rows:
        try:
            sn = int(r.get("scene"))
        except Exception:
            continue
        if shots.get(sn) == "detail":
            continue
        try:
            n = int(r.get("orange_cats"))
        except Exception:
            continue
        scarf = r.get("basbusa_has_blue_scarf")
        if n == 0:
            problems[sn] = "missing"
        elif n > 1:
            problems[sn] = "duplicate"
        elif scarf is False:
            problems[sn] = "scarf"
    if not problems:
        print("character check: one Basbusa with the blue scarf in every non-insert scene")
        return
    bad = sorted(problems)
    if len(bad) > MAX_CHARACTER_REDRAW:
        print(f"character check: {len(bad)} scenes off-model, redrawing the first {MAX_CHARACTER_REDRAW}")
        bad = bad[:MAX_CHARACTER_REDRAW]
    print(f"character check: redrawing scene(s) {bad} once ({problems})", flush=True)
    for sn in bad:
        extra = ONE_CAT
        if problems[sn] == "missing":
            extra += (" Basbusa, the small orange kitten, stands in this scene with her BLUE "
                      "scarf around her neck, clearly visible.")
        elif problems[sn] == "scarf":
            extra += (" Basbusa wears her BLUE scarf around her neck, clearly visible - the only "
                      "cat in the frame is her.")
        gen_one(sn, ep["scenes"][sn - 1], style_idx, extra)
        print("scene redrawn:", sn, problems[sn], flush=True)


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

    # Sherif 2026-12-08: bounded insert redraw, off during a rework draw (that already redrew
    # the whole set, and a rework may spend only one extra image set).
    if os.environ.get("IMAGE_CHECK", "1") == "1" and os.environ.get("INSERT_FIX", "1") != "0":
        try:
            insert_fix(ep, style_idx)
        except QuotaOut:
            print("insert redraw skipped (image quota out): keeping the images we have", flush=True)
        except (SystemExit, Exception) as e:
            print("insert redraw skipped:", e, flush=True)

    # Sherif 2026-12-10: a normal scene that loses Basbusa, loses her scarf or draws her twice
    # gets the same bounded single redraw an insert gets. Off with CHARACTER_FIX=0.
    if os.environ.get("IMAGE_CHECK", "1") == "1" and os.environ.get("CHARACTER_FIX", "1") != "0":
        try:
            character_fix(ep, style_idx)
        except QuotaOut:
            print("character redraw skipped (image quota out): keeping the images we have", flush=True)
        except (SystemExit, Exception) as e:
            print("character redraw skipped:", e, flush=True)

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
