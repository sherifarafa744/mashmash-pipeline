"""Character-consistency check before publish (Sherif 2026-12-03).

One Basbusa and only one: the small orange/ginger kitten wearing the BLUE scarf.
No second orange cat in any scene (the pipeline never draws one - companions are
cream, grey or black), and the scarf sits on Basbusa, not on some other cat.

Runs on the generated scene images with ONE Gemini vision call. A violation
stops the publish (exit 1) exactly like the similarity gate: main.py parks the
build at the manual gate and the report goes to the user for the decision.

If the vision call itself fails (quota, 503, no key), the check WARNS and
passes. An API outage must not cost a slot (continuity rule).

Runs standalone too: python pipeline/charcheck.py
"""
import base64, json, os, pathlib, sys, time, urllib.request

import character

ROOT = pathlib.Path(__file__).resolve().parent.parent
API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODELS = [os.environ["GEMINI_SCRIPT_MODEL"]] if os.environ.get("GEMINI_SCRIPT_MODEL") else [
    "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash"]

PROMPT = """You check cartoon scene images of the same story before it is
published. The main character is Basbusa: a SMALL orange/ginger kitten who wears a
BLUE scarf. Other characters are never orange (they are cream, grey or black).
Ghorab is a glossy black crow (a bird), with a beak, wings, a chipped gold ring
on one leg and one white wing feather. Never include him or any other bird in
the cats list or cat counts. A real black cat is still a cat, even next to Ghorab.

For EACH image answer:
1. orange_cats: how many orange/ginger cats appear in it.
2. basbusa_has_blue_scarf: true only if the small orange cat wears a blue scarf.
3. shows_surprise: true if this image unmistakably shows the thing described as
   SURPRISE below (large and central, obvious at a glance, not a hint in the
   background).
4. other_cat_with_blue_scarf: true if any cat OTHER than Basbusa wears a blue
   scarf (the blue scarf belongs to Basbusa alone).
5. people_or_hands: how many HUMANS appear - a person, a human hand, an arm,
   fingers or a human face. Never count the cat's paws or the cat's face.
6. cats: one entry per cat in the image, each with "coat" (orange, cream, grey,
   black or other), "eyes" (amber, green, blue, black or other), "eyes_count" (count the
   eyes drawn on that cat's face and give the number - a cat has exactly two), "legs"
   (how many legs or paws are visible, 0 to 4), and "scarf" (true only if that cat wears
   a blue scarf). Empty list when there is no cat.

Reply STRICT JSON only, one entry per image in the order given:
[{"scene": 1, "orange_cats": 1, "basbusa_has_blue_scarf": true,
  "shows_surprise": true, "other_cat_with_blue_scarf": false,
  "people_or_hands": 0,
  "has_text_overlay": false,
  "cats": [{"coat": "orange", "eyes": "amber", "eyes_count": 2, "legs": 4, "scarf": true, "muzzle": "cream", "belly": "cream", "fur": "cartoon"}]}, ...]"""

# main 2026-12-30: the check judges against the design the build actually draws. Under v3 the
# character is a muscular upright cat in trousers, not a small kitten, so the old sentence told
# the model to look for the wrong animal. The question about written marks is new: a signature or
# watermark inside the frame is a failed frame (main 2026-12-29), and it is asked here so the
# build pays nothing extra for it.
if character.DESIGN != "flat":
    PROMPT = PROMPT.replace(
        "The main character is Basbusa: a SMALL orange/ginger kitten who wears a\n"
        "BLUE scarf.",
        "The main character is Basbusa: an anthropomorphic ginger-orange cat with a muscular "
        "human torso, a bare chest with a six-pack, beige trousers with a dark belt, and a long "
        "blue scarf. He stands upright on two legs.")
PROMPT = PROMPT.replace(
    "\n\nReply STRICT JSON only",
    "\n7. has_text_overlay: true if the image contains any signature, watermark, logo, stamp or "
    "written word anywhere, including a name in a corner or letters on a sign or a board. A blank "
    "or blurred sign is false.\n\nReply STRICT JSON only", 1)

# Basbusa's established description (Sherif's character sheet, character.py). The cast check
# compares against THIS, not against whatever scene 1 happened to draw.
BASBUSA = {"coats": ("orange", "ginger"), "eyes": ("amber",)}
# main 2026-12-30: under v3 the torso is bare fur, so a cream belly is no longer expected, and the
# render is painted rather than flat cartoon. DESIGN=flat keeps the old expectations exactly.
TRAITS = ({"scarf": (True,), "muzzle": ("cream",), "belly": ("cream",), "fur": ("cartoon",)}
          if character.DESIGN == "flat" else
          {"scarf": (True,), "muzzle": ("cream",),
           "fur": ("cartoon", "painted", "painterly", "illustrated")})


def identity_issues(row):
    """Deterministic comparison of reported visible traits, not a free-form vision verdict.

    A hidden belly or an out-of-frame eye is not evidence of a different character.
    Missing data makes the result unverified, never clean. Return known defects separately.
    """
    if not isinstance(row, dict) or not isinstance(row.get("cats"), list):
        return [], ["vision row unavailable"]
    cats = row["cats"]
    if len(cats) != 1 or not isinstance(cats[0], dict):
        return [f"expected one cat, saw {len(cats)}"], []
    cat = cats[0]
    # main 2026-12-27: the 18Z long published with a three-eyed cat in its last scenes and the
    # check said nothing - it only named a coat, an eye colour and a scarf. The count is a hard
    # number now: a face carries two eyes and a cat does not grow a fifth leg, and a scene that
    # does is off-model with the number in the flag.
    expected = {"coat": BASBUSA["coats"], "eyes": BASBUSA["eyes"], "eyes_count": (2,),
                "legs": (0, 1, 2, 3, 4), "scarf": TRAITS["scarf"],
                "muzzle": TRAITS["muzzle"], "fur": TRAITS["fur"]}
    if "belly" in TRAITS:
        expected["belly"] = TRAITS["belly"]
    defects, unseen = [], []
    for key, allowed in expected.items():
        value = cat.get(key)
        if isinstance(value, str):
            value = value.strip().lower()
            if value.isdigit():
                value = int(value)
        if value in (None, "", "hidden", "unknown"):
            unseen.append(key)
        elif (key == "scarf" and value is not True) or value not in allowed:
            defects.append(f"{key}={value}")
    return defects, unseen



def people_in(row) -> int:
    """Humans / human hands the vision answer saw (main 2026-12-10: an insert that draws a gold
    hand instead of the clue object is the same class of defect as one that draws the cat)."""
    try:
        return int(row.get("people_or_hands") or 0)
    except Exception:
        return 0


def scene_images():
    out = []
    for i in range(1, 12):
        for ext in ("png", "jpg"):
            p = ROOT / "scenes" / f"scene{i}.{ext}"
            if p.exists():
                out.append((i, p))
                break
    return out


def ask(model, parts):
    body = json.dumps({"contents": [{"role": "user", "parts": parts}],
                       "generationConfig": {"response_mime_type": "application/json"}}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={API_KEY}",
        data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.load(r)
    return out["candidates"][0]["content"]["parts"][0]["text"]


def vision_rows(imgs, surprise: str = ""):
    """One Gemini vision call over (scene_no, path) pairs. Returns rows or None."""
    if not API_KEY or not imgs:
        return None
    prompt = PROMPT
    if surprise:
        prompt += ("\nSURPRISE: " + surprise +
                   "\nThe first frame must show it. For every image answer shows_surprise.")
    parts = [{"text": prompt}]
    for i, p in imgs:
        parts.append({"text": f"scene {i}:"})
        parts.append({"inline_data": {"mime_type": "image/png",
                                      "data": base64.b64encode(p.read_bytes()).decode()}})
    text, last = None, None
    for model in MODELS:
        for attempt in range(2):
            try:
                text = ask(model, parts)
                print("character check model:", model, flush=True)
                break
            except Exception as e:
                last = e
                print(f"{model} failed: {e}", flush=True)
                time.sleep(10)
        if text:
            break
    if not text:
        print(f"CHARACTER CHECK: vision call failed ({last}) - WARN, publish continues")
        return None
    try:
        s = text.strip()
        s = s[s.find("["): s.rfind("]") + 1]
        return json.loads(s)
    except Exception as e:
        print(f"CHARACTER CHECK: could not parse the answer ({e}) - WARN, publish continues")
        return None


def violations(rows, surprise: str = "", shots=None):
    """Per-scene problems: more than one orange cat, no scarf on the small orange cat,
    and (when the episode has one) a first frame that does not show the surprise.
    Detail inserts are exempt from the one-cat rule: the clue object belongs there alone."""
    shots = shots or {}
    bad = []
    for r in rows:
        try:
            n = int(r.get("orange_cats", 1))
        except Exception:
            n = 1
        if shots.get(r.get("scene")) == "detail":
            if n > 0:
                bad.append({"scene": r.get("scene"), "orange_cats": n,
                            "problem": "a detail/prop insert drew a character instead of the clue object"})
            k = people_in(r)
            if k > 0:
                bad.append({"scene": r.get("scene"), "people_or_hands": k,
                            "problem": "a detail/prop insert drew a person or a hand instead of the clue object"})
            if surprise and r.get("scene") == 1 and r.get("shows_surprise") is False:
                bad.append({"scene": 1, "problem": "the visual surprise is not visible in the first frame"})
            continue
        if n > 1 or r.get("basbusa_has_blue_scarf") is False:
            bad.append({"scene": r.get("scene"), "orange_cats": n,
                        "basbusa_has_blue_scarf": r.get("basbusa_has_blue_scarf")})
        if r.get("other_cat_with_blue_scarf") is True:
            bad.append({"scene": r.get("scene"),
                        "problem": "another cat wears Basbusa's blue scarf"})
        if surprise and r.get("scene") == 1 and r.get("shows_surprise") is False:
            bad.append({"scene": 1, "problem": "the visual surprise is not visible in the first frame"})
    return bad


def cast_problems(rows, cast: str = ""):
    """Cats that are not Basbusa and are not a named member of the episode's cast.

    main 2026-12-18: the 18Z Karnak episode passed with "one Basbusa with the blue scarf in every
    non-insert scene" while two frames showed a cream cat with green eyes and a grey kitten
    holding the key. The prompt told the model "other characters are never orange (they are
    cream, grey or black)", so any non-orange cat read as a legitimate companion - even in a
    story whose cast is one cat and a crow. This compares every cat against Basbusa's own
    description and against the cast named in the episode, and reports the rest.

    Diagnostic only: it returns findings for the report and the log, and never stops a publish.

    First live proof, 2026-12-19 15Z (Khan el-Khalili Short): it named three cats - grey coat with
    Basbusa's scarf in scene 2, orange with green eyes in 4 and 5 - and the published review saw
    exactly those three, at 5s, 12s and 15s. A successful detection on one sample, not a fix to
    the character continuity: the episode published with the flag and nothing was redrawn.
    """
    cast = (cast or "").lower()
    out = []
    for r in rows:
        cats = r.get("cats")
        if not isinstance(cats, list):
            continue
        for c in cats:
            if not isinstance(c, dict):
                continue
            coat = str(c.get("coat") or "").lower().strip()
            eyes = str(c.get("eyes") or "").lower().strip()
            if coat in BASBUSA["coats"]:
                # an orange cat is Basbusa; her eyes are the check that it is really her
                if eyes and eyes not in BASBUSA["eyes"] and eyes not in ("other", "hidden", "unknown"):
                    out.append({"scene": r.get("scene"),
                                "problem": f"an orange cat with {eyes} eyes - Basbusa's are amber",
                                "cat": c})
                continue
            # a non-orange cat is only legitimate when the episode's cast names one
            if coat and coat in cast:
                continue
            out.append({"scene": r.get("scene"),
                        "problem": f"a cat that is not Basbusa: {coat or 'unknown'} coat, "
                                   f"{eyes or 'unknown'} eyes",
                        "cat": c})
    return out


def cat_palette_flags(rows, cast: str = "", shots=None):
    """Every cat in a scene must be Basbusa: orange coat, blue scarf (main 2026-12-21).

    A FLAG, never a stop. The rule is decided in code from the vision answer's per-cat list, so
    it reads the same on every build; the model only reports coat, eyes and scarf.

    Why it exists: the 2026-12-21 18Z episode drew five cats in ten scenes and none of them was
    Basbusa (black with amber eyes, cream with blue eyes, black with black eyes, cream with green
    eyes and a scarf). cast_problems named all five and the build published, because a note is not
    a flag. cast_problems also exempts a coat the episode's cast names; this rule does not, it
    labels that cat "named_in_cast" so a reviewer can dismiss it in one glance.

    A pixel-only version was tried first and does not work: the scenes are lit with an orange
    floor and wall, so an orange share of the frame measures the room, not the cat (a frame whose
    only cat is cream measured 0.55 orange, higher than a frame with Basbusa in it at 0.58).
    """
    shots = shots or {}
    cast_l = (cast or "").lower()
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        if shots.get(r.get("scene")) == "detail":
            continue  # an insert must hold no cat at all, and violations already says so
        cats = r.get("cats")
        if not isinstance(cats, list):
            continue
        for c in cats:
            if not isinstance(c, dict):
                continue
            coat = str(c.get("coat") or "").lower().strip()
            eyes = str(c.get("eyes") or "").lower().strip()
            scarf = c.get("scarf") is True
            if coat in BASBUSA["coats"] and scarf:
                if eyes and eyes not in BASBUSA["eyes"] and eyes not in ("other", "hidden", "unknown"):
                    out.append({"scene": r.get("scene"), "cat": c,
                                "problem": f"an orange cat with {eyes} eyes - Basbusa's are amber"})
                continue
            why = []
            if coat not in BASBUSA["coats"]:
                why.append(f"{coat or 'unknown'} coat")
            if not scarf:
                why.append("no blue scarf")
            elif coat not in BASBUSA["coats"]:
                why.append("wearing Basbusa's blue scarf")
            flag = {"scene": r.get("scene"), "cat": c,
                    "problem": "a cat that is not Basbusa: " + " and ".join(why)}
            if coat and coat in cast_l:
                flag["named_in_cast"] = True
            out.append(flag)
    return out


def main() -> None:
    imgs = scene_images()
    if not imgs:
        print("CHARACTER CHECK: no scene images found, nothing to check")
        return
    if not API_KEY:
        print("CHARACTER CHECK: no GEMINI_API_KEY - skipped (publish continues)")
        return
    ep_path = ROOT / "episode.json"
    surprise = ""
    try:
        surprise = (json.loads(ep_path.read_text(encoding="utf-8")).get("surprise") or "").strip()
    except Exception:
        pass
    shots = {}
    try:
        for i, sc in enumerate(json.loads(ep_path.read_text(encoding="utf-8")).get("scenes") or [], 1):
            shots[i] = (sc.get("shot") or "").lower()
    except Exception:
        pass
    prompt = PROMPT
    if surprise:
        prompt += ("\nSURPRISE: " + surprise +
                   "\nThe first frame must show it. For every image answer shows_surprise.")
    parts = [{"text": prompt}]
    for i, p in imgs:
        parts.append({"text": f"scene {i}:"})
        parts.append({"inline_data": {"mime_type": "image/png",
                                      "data": base64.b64encode(p.read_bytes()).decode()}})
    text, last = None, None
    for model in MODELS:
        for attempt in range(2):
            try:
                text = ask(model, parts)
                print("character check model:", model)
                break
            except Exception as e:  # quota / high demand / network
                last = e
                print(f"{model} failed: {e}", flush=True)
                time.sleep(10)
        if text:
            break
    if not text and ("503" in str(last) or "Service Unavailable" in str(last)):
        # Sherif 2026-12-07: a 503 is usually brief, so give it one more pass before
        # writing the episode off as unchecked.
        print("CHARACTER CHECK: vision 503, waiting 20s and retrying once", flush=True)
        time.sleep(20)
        for model in MODELS:
            try:
                text = ask(model, parts)
                print("character check model:", model, flush=True)
                break
            except Exception as e:
                last = e
                print(f"{model} failed: {e}", flush=True)
    if not text:
        (ROOT / "charcheck_report.json").write_text(json.dumps(
            {"status": "not_checked", "reason": f"vision unavailable: {last}",
             "scenes_checked": 0, "violations": [], "stop": False}, ensure_ascii=False, indent=2))
        print(f"CHARACTER CHECK: NOT CHECKED (vision unavailable: {last}) - episode labelled character unchecked")
        return
    try:
        s = text.strip()
        s = s[s.find("["): s.rfind("]") + 1]
        rows = json.loads(s)
    except Exception as e:
        print(f"CHARACTER CHECK: could not parse the answer ({e}) - WARN, publish continues")
        return
    bad = []
    for r in rows:
        try:
            n = int(r.get("orange_cats", 1))
        except Exception:
            n = 1
        scarf = r.get("basbusa_has_blue_scarf", True)
        # Sherif 2026-12-07: a detail/prop insert is the frame that SHOWS the clue. If a
        # character is drawn into it, the clue stops being the subject (the frame review found
        # Basbusa's face where the torn bag, the rope and the feathers should have been).
        if shots.get(r.get("scene")) == "detail":
            # Sherif 2026-12-10: an insert is the clue object ALONE, so no cat and no scarf in
            # it is the correct result - the generic one-cat rule must not flag it. This branch
            # used to fall through and every correct still life stopped the publish.
            if n > 0:
                bad.append({"scene": r.get("scene"), "orange_cats": n,
                            "problem": "a detail/prop insert drew a character instead of the clue object"})
            k = people_in(r)
            if k > 0:
                bad.append({"scene": r.get("scene"), "people_or_hands": k,
                            "problem": "a detail/prop insert drew a person or a hand instead of the clue object"})
            if surprise and r.get("scene") == 1 and r.get("shows_surprise") is False:
                bad.append({"scene": 1, "problem": "the visual surprise is not visible in the first frame"})
            continue
        if n > 1 or scarf is False:
            bad.append({"scene": r.get("scene"), "orange_cats": n,
                        "basbusa_has_blue_scarf": scarf})
        # The visual surprise has to be in the FIRST frame (Sherif 2026-12-04).
        if surprise and r.get("scene") == 1 and r.get("shows_surprise") is False:
            bad.append({"scene": 1, "problem": "the visual surprise is not visible in the first frame",
                        "surprise": surprise})
    cast = ""
    try:
        cast = (json.loads(ep_path.read_text(encoding="utf-8")).get("image_cast") or "").strip()
    except Exception:
        pass
    notes = cast_problems(rows, cast)
    cast_flags = cat_palette_flags(rows, cast, shots)
    report = {"status": "checked", "scenes_checked": len(rows), "violations": bad,
              "cast_notes": notes, "cast_flags": cast_flags, "cast": cast, "stop": bool(bad)}
    (ROOT / "charcheck_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("CHARACTER CHECK:", "STOP" if bad else "OK", f"- {len(rows)} scene(s) checked")
    if notes:
        print(f"CAST NOTE (diagnostic, does not stop): {len(notes)} cat(s) that are not Basbusa",
              flush=True)
        for n in notes:
            print("  cast note:", n, flush=True)
    if cast_flags:
        print(f"CAST FLAG (publishing anyway, review after): {len(cast_flags)} cat(s) that are "
              f"not Basbusa", flush=True)
        for f in cast_flags:
            print("  cast flag:", f, flush=True)
    for b in bad:
        print("  violation:", b)
    if bad:
        print("publish stopped pending the user's decision (gate waits for go-/nogo- tag)")
        sys.exit(1)


if __name__ == "__main__":
    main()
