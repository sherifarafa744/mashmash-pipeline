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
import base64, json, os, pathlib, re, sys, time, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import character
from character import (image_prompt, build_prompt, scene_description, SHOTS,
                       style_text, CHARACTER)
import mode

ACCOUNT = os.environ["CF_ACCOUNT_ID"]
TOKEN = os.environ["CF_API_TOKEN"]
ROOT = pathlib.Path(__file__).resolve().parent.parent

ONE_CAT = ("IMPORTANT: exactly ONE cat in this image - no second cat, no kitten, no "
           "duplicate of Basbusa, no other orange animal anywhere in the frame.")

# main 2026-12-24: a scene that came back holding a crowd gets one extra draw for the count.
# main 2026-12-29: that extra draw now covers ANY named defect, not only a crowd.
MAX_SECOND_REDRAW = 2


def _verdict_defects(verdict) -> list:
    """The named defects in a scene's verdict, or an empty list.

    identity_issues writes "key=value" ("eyes=green", "legs=5") and a crowd writes
    "expected one cat, saw 3"; a detail insert writes "a cat in an object insert".
    """
    v = str(verdict or "")
    if v.startswith("off-model: "):
        return [p.strip() for p in v[len("off-model: "):].split(",") if p.strip()]
    if v.startswith("detail: "):
        return [v[len("detail: "):].strip()]
    return []


def _second_extra(verdict) -> str:
    """The second draw's instruction, naming the defect the check reported (main 2026-12-29).

    "التعليمات تسمّي العيب نفسه": a draw that only says "try again" comes back with the same
    eyes. Every defect the check can name gets its own sentence here.
    """
    v = str(verdict or "")
    says = []
    if "expected one cat" in v:
        says.append("ONE CAT ONLY. The frame holds exactly one cat: Basbusa, the small orange "
                    "kitten with the cream muzzle, amber irises and blue scarf. No second cat, "
                    "no kitten, no extra orange animal anywhere in the frame, not even small or "
                    "partly hidden. Any other character is the black crow Ghorab, or a seagull.")
    m = re.search(r"eyes=(\w+)", v)
    if m and m.group(1).lower() not in ("amber",):
        says.append(f"The eyes were drawn {m.group(1)}; Basbusa's irises are AMBER. Draw round "
                    "amber irises, both eyes the same colour.")
    m = re.search(r"eyes_count=(\d+)", v)
    if m:
        says.append(f"The face carried {m.group(1)} eyes. A cat has exactly TWO eyes: draw "
                    "exactly two, and nothing else that reads as an eye.")
    m = re.search(r"legs=(\d+)", v)
    if m:
        says.append(f"{m.group(1)} legs were visible. A cat has four legs and paws: draw four.")
    m = re.search(r"coat=(\w+)", v)
    if m:
        says.append(f"The coat was drawn {m.group(1)}; Basbusa is an orange/ginger kitten with a "
                    "cream muzzle and a cream belly.")
    if "scarf=False" in v:
        says.append("Basbusa wears her BLUE scarf around her neck in this frame.")
    m = re.search(r"muzzle=(\w+)", v)
    if m:
        says.append(f"The muzzle was drawn {m.group(1)}; it must be CREAM.")
    m = re.search(r"belly=(\w+)", v)
    if m:
        says.append(f"The belly was drawn {m.group(1)}; it must be CREAM.")
    m = re.search(r"fur=(\w+)", v)
    if m:
        says.append(f"The fur read {m.group(1)}; keep the fixed cartoon cat design, not real fur.")
    if "cat in an object insert" in v:
        says.append("Draw the object alone as a still life: NO character, NO cat, no Basbusa, "
                    "nothing alive in the frame. " + INSERT_REFRAME)
    if not says:
        says.append("Fix this defect and keep the rest of the frame as it is: " + v)
    return " ".join(says)


class QuotaOut(Exception):
    """Cloudflare's daily image allocation is gone (handled in main: fallback or drop).

    THE QUOTA RULE (main 2026-12-30): the free allocation is 10,000 neurons a day and that is
    roughly TWO builds. A verification build is NEVER extra on a day with slots - it has to be a
    slot's own build, run behind the gate (GATE=1) so the frames can be looked at before publish.
    On 2026-12-30 two gated test builds spent the day's quota and the 18Z long slot died at scene
    2 with "image quota out: the slot is dropped". Count the builds before spending any: two slots
    a day means zero spare builds, and the long slot needs the most images.
    """


def gen_one(i: int, scene: dict, style_idx: int, extra: str = "", seed=None) -> None:
    still = (scene.get("shot") or "").strip().lower() == "detail"
    # main 2026-12-15: every prompt, first draw or repair, is assembled in character.build_prompt,
    # which appends the episode's locked style verbatim. Nothing here adds style words.
    prompt = build_prompt(scene_description(scene, still=still), style_idx, extra=extra, still=still)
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
                # main 2026-12-15: this retry used to inject "flat children's-book illustration",
                # a different style from the episode's locked one, so a filtered scene came back
                # looking like a different film. Keep the character and the locked style; drop
                # only the scene sentence that tripped the filter.
                safe_prompt = build_prompt(
                    SHOTS.get((scene.get("shot") or "").strip().lower(), "") +
                    " A simple, friendly scene", style_idx, still=still)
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
    scene_path = ROOT / "scenes" / f"scene{i}.png"
    scene_path.write_bytes(base64.b64decode(out["result"]["image"]))
    # main 2026-12-12: flux signs the corner of some frames. The 9:16 window the episode and the
    # thumbnail use cuts that corner out, so this only reports it - but a silent signature is how
    # one reached the public thumbnail in the first place.
    try:
        import corner
        if corner.corner_has_watermark(str(scene_path)):
            print(f"scene {i}: the model signed the bottom-right corner - cropped out of the "
                  "frame and the thumbnail", flush=True)
    except Exception:
        pass
    print("scene", i, "ok" + (" (retry)" if extra else ""))


MAX_INSERT_REDRAW = 3
MAX_INSERT_REFRAIM = 3
INSERT_NO_CHARACTER = ("Absolutely no cat, no animal, no character, no person, no hand anywhere "
                       "in this frame: the clue object is the only subject.")
# main 2026-12-10: the negative redraw is not enough - the model drew the cat into inserts 2, 4
# and 7 again with a clean prompt and an explicit "no cat" instruction. Flux largely ignores
# negatives, so the second round reframes the OBJECT positively instead of forbidding the cat.
# The insert carries the clue, and a cat face over it hides the clue.
# main 2026-12-15: this used to say "macro product photograph ... studio light ... shallow depth
# of field", which is a PHOTOGRAPH - the reframed insert came back as a photo in a cartoon
# episode (the photoreal cat on a tap in HSN5BT0lW5c). Same reframing, drawn in the episode's
# own style, which is appended at the call site where the locked descriptor is in hand.
INSERT_REFRAME = ("A close illustration of the object itself: the object fills the frame, resting on "
                  "the surface it belongs to, light from the left, crisp drawn texture, the "
                  "background simple and empty. The object is the only subject in the picture.")


def _inserts_with_a_character_or_person(shots: dict, imgs: list):
    """Scene numbers among the detail inserts whose image is not a clean object still life: a cat
    of ANY colour, or a human hand / person / face (people_or_hands) - main 2026-12-10: a gold hand
    in an insert is the same class of defect as the cat, so the same bounded rounds repair it.

    main 2026-12-25: this counted `orange_cats` only, so a GREY cat in an insert read as clean. The
    09Z Short shipped its scene 4 insert as a grey green-eyed cat in the blue scarf while this
    check printed "every detail insert shows the object alone". The per-cat list sees them all.
    None when the vision call could not answer (an outage must never cost a slot)."""
    import charcheck
    rows = charcheck.vision_rows(imgs, "")
    if not rows:
        return None
    bad = set()
    for r in rows:
        try:
            sn = int(r.get("scene"))
        except Exception:
            continue
        if shots.get(sn) != "detail":
            continue
        cats = r.get("cats")
        n_cats = len(cats) if isinstance(cats, list) else 0
        try:
            n_cats = max(n_cats, int(r.get("orange_cats") or 0))
        except Exception:
            pass
        if n_cats > 0 or charcheck.people_in(r) > 0:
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
        gen_one(sn, ep["scenes"][sn - 1], style_idx,
                INSERT_REFRAME + " Drawn in exactly the same style as the rest of this episode: "
                + style_text(style_idx) + ".")
        print("insert reframed:", sn, flush=True)


def _record_character_state(verdicts: dict, redrawn=None, note: str = "",
                            unverified=None, defects=None, second=None, overlay=None) -> None:
    """Record the per-scene character verdict for the rest of the build (main 2026-12-12).

    A redraw that comes back with two Basbusas used to leave no trace: the log claimed the set
    was dirty, the state was thrown away, and gen_thumbnail took scene 1 regardless - so the
    duplicate became the public face of the episode. This file is what gen_thumbnail reads to
    pick a scene that is actually on-model. Best effort: a write failure never costs a slot."""
    try:
        (ROOT / "scenes").mkdir(exist_ok=True)
        (ROOT / "scenes" / "character_state.json").write_text(
            json.dumps({"verdicts": {str(k): v for k, v in verdicts.items()},
                        "redrawn": redrawn or [], "note": note,
                        "unverified": unverified or [],
                        "defects": {str(k): v for k, v in (defects or {}).items()},
             "second_redraw": {str(k): v for k, v in (second or {}).items()},
             "text_overlay": sorted(overlay or [])},
                       ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception as e:  # never fail a build over bookkeeping
        print("character state not written:", e, flush=True)


def character_fix(ep: dict, style_idx: int) -> None:
    """Check the final art after style corrections. Redraw each definite mismatch at most once."""
    import charcheck
    shots = {i: (sc.get("shot") or "").strip().lower()
             for i, sc in enumerate(ep.get("scenes") or [], 1)}
    # main 2026-12-23: detail inserts were skipped entirely, and tonight's long put a white cat
    # with green eyes over the valve in one of them. They are checked now for the opposite rule: an
    # object still must hold no character at all.
    files = {i: ROOT / "scenes" / f"scene{i}.png" for i in shots}
    verdicts = {i: ("detail" if shot == "detail" else "unknown") for i, shot in shots.items()}
    # main 2026-12-30: a signature or watermark inside the frame is a failed frame (main
    # 2026-12-29). The vision call already answers has_text_overlay, so collecting it costs
    # nothing; the re-roll below happens once and never drops a scene.
    overlays = set()

    def observe(ids):
        imgs = [(i, files[i]) for i in ids if files[i].exists()]
        rows = charcheck.vision_rows(imgs, "") if imgs else None
        indexed = {str(r.get("scene")): r for r in (rows or []) if isinstance(r, dict)}
        defects = {}
        for i in ids:
            if shots.get(i) == "detail":
                row = indexed.get(str(i)) or {}
                cats = row.get("cats") if isinstance(row, dict) else None
                n_cats = len(cats) if isinstance(cats, list) else row.get("orange_cats")
                if isinstance(n_cats, int) and n_cats > 0:
                    defects[i] = [f"{n_cats} cat(s) in a detail insert"]
                    # main 2027-01-02: the insert prompt carries no character block, so a cat the
                    # model draws anyway has no eye colour to hold it and came back green three
                    # nights running at the same clue insert. Name the eyes in the verdict so the
                    # redraw's instruction can name them too.
                    eyes = []
                    if isinstance(cats, list):
                        for c in cats:
                            e = str((c or {}).get("eyes") or "").lower().strip()
                            if e and e not in ("amber", "hidden", "unknown", "other"):
                                eyes.append(e)
                    verdicts[i] = ("detail: a cat in an object insert, eyes="
                                   + "/".join(sorted(set(eyes))) if eyes
                                   else "detail: a cat in an object insert")
                else:
                    verdicts[i] = "detail"
                continue
            row = indexed.get(str(i))
            if isinstance(row, dict) and row.get("has_text_overlay") is True:
                overlays.add(i)
            bad, unseen = charcheck.identity_issues(row)
            if bad:
                defects[i] = bad
                verdicts[i] = "off-model: " + ", ".join(bad)
            elif unseen:
                verdicts[i] = "unverified: " + ", ".join(unseen)
            else:
                verdicts[i] = "clean"
        return defects

    bad = observe(files)
    redrawn = []
    for i, reasons in sorted(bad.items()):
        print(f"character check: scene {i} off-model ({', '.join(reasons)}); one redraw", flush=True)
        original = files[i].read_bytes() if files[i].exists() else None
        if shots.get(i) == "detail":
            extra = ("Draw the object alone as a still life: NO character, NO cat, no Basbusa, "
                     "nothing alive in the frame. If a cat is drawn anyway its eyes are AMBER, "
                     "never green. " + INSERT_REFRAME)
        else:
            extra = (ONE_CAT + " Show the cream muzzle, amber irises and blue scarf as clearly as "
                     "the shot allows. Use the exact cartoon cat design fixed in the prompt, not "
                     "realistic fur.")
        try:
            gen_one(i, ep["scenes"][i - 1], style_idx, extra)
        except QuotaOut:
            if original is not None:
                files[i].write_bytes(original)
            print("character redraw quota exhausted; keeping remaining scenes with flags", flush=True)
            break
        except (SystemExit, Exception) as e:
            if original is not None:
                files[i].write_bytes(original)
            print(f"character redraw {i} failed; keeping previous image with flag: {e}", flush=True)
        else:
            redrawn.append(i)
    if redrawn:
        observe(redrawn)

    # main 2026-12-24: "منع أكتر من قطة واحدة في أي مشهد فيه بسبوسة - لو الموديل حط تلات، يتعاد
    # رسمه". Tonight's long opened on THREE orange cats (two extras plus Basbusa) and published:
    # the one redraw had already been spent, or it came back with the crowd again. A crowd in a
    # scene that holds Basbusa gets one more draw, with the count said first and the extras named.
    # main 2026-12-29: "نفّذ توسيع المحاولة التانية لأي عيب مُسمّى (العيون وغيرها)، والتعليمات
    # تسمّي العيب نفسه". Tonight's 18Z long published scene 6 with green eyes while 0.97s, 13.0s
    # and the cover were amber: the one redraw had been spent and the second draw only ever ran
    # for a cat count, so "eyes=green" was reported and never repaired. Any named defect now gets
    # the second draw, its instruction names the defect, and a failed draw restores the original.
    second = [(i, str(v)) for i, v in sorted(verdicts.items()) if _verdict_defects(v)]
    # a crowd is the most visible defect, so it keeps the front of the queue
    second.sort(key=lambda t: (0 if "expected one cat" in t[1] else 1, t[0]))
    second_done = {}
    for i, verdict in second[:MAX_SECOND_REDRAW]:
        print(f"character check: scene {i} still off-model ({verdict}); "
              "one more draw naming the defect", flush=True)
        original = files[i].read_bytes() if files[i].exists() else None
        try:
            gen_one(i, ep["scenes"][i - 1], style_idx, _second_extra(verdict))
        except QuotaOut:
            if original is not None:
                files[i].write_bytes(original)
            print("second character redraw quota exhausted; keeping flags", flush=True)
            break
        except (SystemExit, Exception) as e:
            if original is not None:
                files[i].write_bytes(original)
            print(f"second character redraw {i} failed; keeping the flag: {e}", flush=True)
            continue
        if i not in redrawn:
            redrawn.append(i)
        second_done[i] = verdict
        observe([i])
    # main 2026-12-30: re-roll a frame that carries a written mark, once. If the mark survives,
    # keep the frame and flag it: a build never stalls and never loses a scene over a signature.
    marked = sorted(overlays)
    rerolled = []
    for i in marked:
        if i in second_done or i in redrawn:
            continue
        print(f"character check: scene {i} carries a written mark; one re-roll without text",
              flush=True)
        original = files[i].read_bytes() if files[i].exists() else None
        try:
            gen_one(i, ep["scenes"][i - 1], style_idx,
                    "No text, no letters, no words, no signature, no watermark, no logo anywhere "
                    "in this image. Keep the same scene, the same character and the same style.")
        except QuotaOut:
            if original is not None:
                files[i].write_bytes(original)
            print("text-overlay re-roll quota exhausted; keeping the frame with a flag", flush=True)
            break
        except (SystemExit, Exception) as e:
            if original is not None:
                files[i].write_bytes(original)
            print(f"text-overlay re-roll {i} failed; keeping the frame: {e}", flush=True)
            continue
        overlays.discard(i)
        rerolled.append(i)
        observe([i])
    if rerolled:
        print(f"TEXT OVERLAY: re-rolled scene(s) {rerolled} for a written mark", flush=True)
    if overlays:
        print(f"TEXT OVERLAY FLAG: scene(s) {sorted(overlays)} still carry a mark - kept, review "
              "after", flush=True)

    # main 2026-12-25: "الفلاج لازم يعني حاجة شوفتها". "unverified" means the vision call reported
    # no trait, not that the frame is wrong: the 18Z long carried character_identity on 8 scenes
    # for that reason alone. Only a defect raises character_identity now.
    off = {i: v for i, v in verdicts.items()
           if v not in ("clean", "detail") and not str(v).startswith("unverified")}
    unv = sorted(i for i, v in verdicts.items() if str(v).startswith("unverified"))
    if second_done:
        print(f"SECOND REDRAW: {len(second_done)} scene(s) drawn again for a named defect: "
              f"{second_done}", flush=True)
    _record_character_state(verdicts, redrawn,
                            "written design; unresolved scenes flagged" if (off or unv)
                            else "written design matches", unverified=unv, defects=off,
                            second=second_done, overlay=sorted(overlays))
    if off:
        print(f"CHARACTER IDENTITY FLAG: {off}", flush=True)
    if unv:
        print(f"CHARACTER UNVERIFIED: scene(s) {unv} - the vision call reported no traits for them; "
              "not a defect, and it does not raise character_identity", flush=True)


def draw_order(n: int) -> list:
    """The order the scenes are drawn in: 2..n, then scene 1 (main 2026-12-22).

    The first frame is the one that drifts, and it is also the thumbnail: on the 2026-12-22 09Z
    Short scene 1 came back as a 3D render while scenes 2-5 were flat vector cartoon, so the
    episode opened in one style and the cover carried the odd one out. Scene 1 is drawn last now,
    after the rest of the set exists, and its prompt carries the episode's look spelled out."""
    if n <= 0:
        return []
    return list(range(2, n + 1)) + [1]


def scene_seeds(ep: dict) -> dict:
    """A seed per scene, computed in scene order so a held pair keeps sharing one.

    The seeds used to be assigned inside the draw loop, so reordering the draws would have split
    a held pair that straddles the new order (scenes 1 and 2)."""
    seeds, hold_n = {}, 0
    for i, scene in enumerate(ep.get("scenes") or [], 1):
        if scene.get("hold"):
            seeds[i] = 7000 + (hold_n // 2) * 131 + len(ep.get("title") or "")
            hold_n += 1
    return seeds


def first_frame_extra(style_idx: int) -> str:
    """The style sentence every scene is drawn with, on top of the episode's locked style.

    Text only: the model takes no reference image, so the lever is naming the look and, for the
    flat styles, naming what it must not be - the same wording the style check's redraw uses.
    main 2026-12-24: this used to be scene 1's alone (it was drawn last, in the set's own look);
    the opening and the end card then came back 3D inside one 18-second Short, so the preset now
    goes on every scene and the name is kept for the tests and the older callers."""
    try:
        import stylecheck
        lab = stylecheck.intended_label(style_idx)
        if lab == "flat_cartoon":
            return stylecheck.REDRAW
        if lab == "painterly":
            # main 2026-12-25: the 09Z Short was this style and three of its five frames came back
            # as glossy cel_3d renders. The descriptor names no 3D at all, so the preset says what
            # NOT to draw, the way the flat wording does.
            return ("Draw this as a painted illustration, the same look as every other scene of "
                    "this episode: visible brush texture, soft paper edges, watercolour washes, "
                    "no 3D render, no cel shading, no smooth rounded plastic volumes, no Pixar or "
                    "game-character look, no glossy studio lighting, no photorealism.")
    except Exception:
        pass
    return ""


def _save_checks(ep: dict) -> None:
    """Write the pass results into episode.json (main 2026-12-25).

    The per-attempt lines of the style, caption and character passes live in the job log, and
    GitHub truncates that step ("This step has been truncated due to its large size"): after the
    09Z build the review could not read which scenes were redrawn or how many attempts each took.
    episode.json is committed with the episode and assemble.py keeps unknown keys, so the numbers
    are written here for the next review.
    """
    try:
        checks = {}
        for name, fname in (("style", "style_state.json"),
                            ("caption_match", "caption_match_state.json"),
                            ("character", "character_state.json")):
            try:
                checks[name] = json.loads((ROOT / "scenes" / fname).read_text(encoding="utf-8"))
            except Exception:
                continue
        if not checks:
            return
        # main 2026-12-27: the 18Z long's episode.json carried "caption_match": null - the review
        # read a pass that recorded nothing and could not tell whether it ran or what it found. A
        # pass that leaves no state now says so in writing, never as null.
        for name in ("style", "caption_match", "character"):
            if name in checks and checks[name] is None:
                checks[name] = {"recorded": False,
                                "note": f"the {name} pass left no state this build"}
                print(f"  {name}: the pass left no state this build - recorded as such",
                      flush=True)
        ep["checks"] = checks
        (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
        st = checks.get("style") or {}
        fin = st.get("final") or {}
        print("check results saved to episode.json: " + ", ".join(sorted(checks)), flush=True)
        if st:
            print(f"  style: reference {st.get('reference')} ({st.get('reference_source')}), "
                  f"three_d {st.get('three_d')}, redrawn {st.get('redrawn')}, "
                  f"attempts {st.get('attempts')}, still off {st.get('still_off')}", flush=True)
        if fin:
            print(f"  style final: three_d {fin.get('three_d')}, redrawn {fin.get('redrawn')}, "
                  f"attempts {fin.get('attempts')}, still off {fin.get('still_off')}", flush=True)
        cm = checks.get("caption_match") or {}
        if cm:
            print(f"  caption match: rewritten {cm.get('rewritten')}, redrawn {cm.get('redrawn')}, "
                  f"still off {cm.get('still_off')}", flush=True)
        ch = checks.get("character") or {}
        if ch:
            off = {k: v for k, v in (ch.get("verdicts") or {}).items()
                   if v not in ("clean", "detail")}
            print(f"  character: redrawn {ch.get('redrawn')}, off-model {off}", flush=True)
    except Exception as e:  # bookkeeping never costs a slot
        print("check results not saved:", e, flush=True)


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
    (ROOT / "scenes" / "character_state.json").unlink(missing_ok=True)  # nor a stale verdict
    drawn = 0
    _seeds = scene_seeds(ep)
    # main 2026-12-24: ONE preset for every scene, not only the first. The opening and the end
    # card came back 3D while the middle of the same 18 seconds read flat: scene 1 was the only
    # frame drawn with the style lock's own wording, so the rest of the set had nothing holding it
    # to the look. The same words now go on every prompt of the episode.
    _preset = first_frame_extra(style_idx)
    try:
        for i in draw_order(len(ep["scenes"])):
            scene = ep["scenes"][i - 1]
            gen_one(i, scene, style_idx, extra=_preset, seed=_seeds.get(i))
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

    # main 2026-12-15: one style per episode, MEASURED. The style is locked at the source
    # (character.style_text) and this labels every scene against it, names any scene that reads
    # differently, redraws it once and re-checks. Never blocks the slot; off with STYLE_CHECK=0.
    if os.environ.get("STYLE_CHECK", "1") != "0":
        try:
            import stylecheck
            stylecheck.check_and_fix(ep, style_idx)
        except QuotaOut:
            print("style check skipped (image quota out): keeping the images we have", flush=True)
        except (SystemExit, Exception) as e:
            print("style check skipped:", e, flush=True)

    # This is last so repairs made by the style check also get compared to the written design.
    if os.environ.get("IMAGE_CHECK", "1") == "1" and os.environ.get("CHARACTER_FIX", "1") != "0":
        try:
            character_fix(ep, style_idx)
        except QuotaOut:
            print("character redraw skipped (image quota out): keeping the images we have", flush=True)
        except (SystemExit, Exception) as e:
            print("character redraw skipped:", e, flush=True)

    # main 2026-12-23: the style pass runs BEFORE the character redraws, so a scene redrawn for its
    # identity is never style-checked in the form it ships in. This is the last look at the final
    # art: every scene the character pass redrew, plus the end card (the last scene, which carries
    # the question), against the style the episode is actually drawn in.
    if os.environ.get("STYLE_CHECK", "1") != "0":
        try:
            import stylecheck
            stylecheck.recheck_final(ep, style_idx)
        except QuotaOut:
            print("style recheck skipped (image quota out): keeping the final art", flush=True)
        except (SystemExit, Exception) as e:
            print("style recheck skipped:", e, flush=True)

    if os.environ.get("IMAGE_CHECK", "1") != "1":
        return

    # main 2026-12-24: a caption may name only what its FINAL frame shows. The caption review
    # compares each caption to its image_prompt, so a render that dropped the named subject still
    # passed it: at 12.0s of the 09Z Short the caption had the crow flying off with the sandwich
    # over a close-up of Basbusa's face, Ghorab a beak at the edge. This reads the frame that
    # ships. The silent slot re-cuts its own caption; the narrated slot, whose caption IS the
    # recorded voice, redraws the frame instead. Never blocks the slot; off with CAPTION_MATCH=0.
    if os.environ.get("CAPTION_MATCH", "1") != "0":
        try:
            import capmatch
            _cm = capmatch.fix(ep, style_idx)
            # a redrawn frame is art the style pass has not seen, and the style pass runs first
            if _cm.get("redrawn") and os.environ.get("STYLE_CHECK", "1") != "0":
                import stylecheck
                stylecheck.recheck_final(ep, style_idx)
        except QuotaOut:
            print("caption match skipped (image quota out): keeping the captions we have", flush=True)
        except (SystemExit, Exception) as e:
            print("caption match skipped:", e, flush=True)
    # main 2026-12-25: the pass results go into episode.json, which is committed with the episode.
    # The job log is truncated by GitHub, so this file is the only place the numbers survive.
    _save_checks(ep)
    # main 2026-12-12: this line used to sit after a zero-iteration loop, so it always reported
    # the set as dirty whether or not the redraw had worked. Read the recorded verdicts instead,
    # so the log tells the truth.
    try:
        st = json.loads((ROOT / "scenes" / "character_state.json").read_text(encoding="utf-8"))
        off = {k: v for k, v in (st.get("verdicts") or {}).items()
               if v not in ("clean", "detail")}
    except Exception:
        print("image check: no character state recorded this build", flush=True)
        return
    if off:
        print(f"image check: still off-model after the bounded redraw {off} - publishing with a "
              "flag, review after", flush=True)
    else:
        print("image check: every non-insert scene is on-model", flush=True)


if __name__ == "__main__":
    sys.exit(main())
