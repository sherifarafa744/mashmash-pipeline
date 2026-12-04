"""Standalone episodes: self-contained Basbusa stories (Sherif 2026-12-03).

One Short that opens, turns and resolves inside itself. A cold viewer who has
never seen Basbusa gets a complete story from it. No part number, no "الجزء",
no cliffhanger, no "انتظروا", no continuation hook.

Premises live in premises.json, written ahead of time and rotated: this script
takes the first unused premise and marks it used, so a slot never invents a
premise under time pressure and two standalones never share a setting, a
problem or a kind of danger.

Writes episode.json in the same shape the rest of the pipeline expects, so
gen_voice / gen_images / assemble / the pre-publish checks / upload all run
unchanged (upload.py skips the part number and the arc playlist when
episode.json says "standalone": true).

Runs standalone too: python pipeline/standalone.py
"""
import json, os, pathlib, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODELS = [os.environ["GEMINI_SCRIPT_MODEL"]] if os.environ.get("GEMINI_SCRIPT_MODEL") else [
    "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]

SYSTEM = """You write a SELF-CONTAINED vertical YouTube Short about Basbusa
(بسبوسة), a small female cartoon cat with a blue scarf. There is NO voiceover and NO
spoken narration: the picture, the music, the sound effects and a few short bilingual
captions carry it (Sherif 2026-12-04: 15-22 seconds, one visual surprise, no speech).

Basbusa is an EGYPTIAN STREET CAT: the story happens in a real Egyptian place - a
Mansoura alley, a Cairo market, the Alexandria corniche, the tram, a baladi bakery, a
baladi wedding - and the place is part of the surprise, not a backdrop.

The whole episode is built around ONE VISUAL SURPRISE: something impossible or
spectacular that the eye catches in the FIRST SECOND and the brain explains a beat
later. A transformation, an object at the wrong scale (a fish the size of a car, a
loaf of bread as big as a door), a rescue vehicle where no vehicle fits, something
that turns out to be something else. It is a surprise, not a plot: no villain needed,
no explanation in words.

Return STRICT JSON only:
{"title": "...", "title_en": "...", "surprise": "...", "surprise_en": "...",
 "scenes": [{"caption": "...", "caption_en": "...", "image_prompt": "..."}, ...],
 "end_question": "...", "end_question_en": "...", "story_type": "silent_twist"}

Rules:
- 5 or 6 scenes, whole Short 15-22 seconds. Scene 1 IS the surprise: its image_prompt
  puts the impossible thing large, central and unmistakable in the frame, with Basbusa
  in the same shot, from the very first frame. No build-up, no calm establishing shot.
- surprise: one short sentence in Arabic naming exactly what is impossible in the first
  frame. surprise_en: the same thing in English, concrete and visual, written so an
  image model can draw it ("a whole bakery oven turned into a red fire truck, as tall as
  the house, parked inside the narrow alley"). The English line is attached to the
  scene 1 image prompt, so it must describe the picture, not the idea.
- captions: one short Arabic caption per scene, at most 6 words, Egyptian dialect, the
  beat itself ("الفرن بقى عربية إطفاء", "العيش طلع أكبر من الباب") - not narration, no
  dialogue, no question. caption_en: the same beat in 2-4 English words.
- The story still resolves: scenes 2-5 show the consequence and the fix, and the last
  caption closes it with a feeling. No cliffhanger, no "انتظروا", no next part, no
  الجزء, no part number anywhere in the title or captions.
- Title: the surprise first (بسبوسة + the impossible thing), under 70 characters, 1-2
  emojis, and it names the Egyptian place where it happens. title_en: a short English
  version.
- image_prompt: English visual description, no text in the image. Exactly ONE orange
  cat (Basbusa) in every scene, always wearing her blue scarf; every other cat is
  cream, grey or black and never wears the scarf. Never two orange cats in one scene.
- end_question: ONE short Egyptian Arabic question about this story that a viewer can
  answer in three words, shown as text after the episode. Not a hook for a next part.
  end_question_en: the same in one short English sentence.
- Never frame it as for children (no للأطفال, no kids framing).
- Do not import places or objects from other stories - the port, docks, chests and the
  cat gang are closed."""


import playbook as _playbook  # the playbook every build reads before it writes a prompt
SYSTEM = SYSTEM + "\n\n" + _playbook.prompt_block()


def pick_premise():
    path = ROOT / "premises.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for p in data["premises"]:
        if not p.get("used_at"):
            return p, data, path
    raise SystemExit("no unused standalone premise: write more in premises.json")


def recent_episodes(n=5):
    rows = []
    try:
        for line in (ROOT / "episode_log.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    except Exception:
        pass
    return [{"title": r.get("title"), "opening_line": r.get("opening_line"),
             "art_style_idx": r.get("art_style_idx"), "story_type": r.get("story_type"),
             "setting": r.get("setting")} for r in rows[-n:]]


def problems(ep):
    out = []
    title = ep.get("title") or ""
    scenes = ep.get("scenes") or []
    if not (5 <= len(scenes) <= 6):
        out.append(f"{len(scenes)} scenes (need 5 or 6)")
    if not (ep.get("surprise") or "").strip():
        out.append("missing surprise")
    if not (ep.get("surprise_en") or "").strip():
        out.append("missing surprise_en (the English description the image is drawn from)")
    if "الجزء" in (title or ""):
        out.append("title contains الجزء")
    if "انتظروا" in json.dumps(ep, ensure_ascii=False):
        out.append("contains انتظروا (continuation hook)")
    if ep.get("cliffhanger"):
        out.append("cliffhanger is not empty")
    if not (ep.get("title_en") or "").strip():
        out.append("missing title_en")
    for i, sc in enumerate(scenes, 1):
        cap = (sc.get("caption") or "").strip()
        if not cap:
            out.append(f"scene {i} missing caption")
        elif len(cap.split()) > 6:
            out.append(f"scene {i} caption over 6 words")
        if not (sc.get("caption_en") or "").strip():
            out.append(f"scene {i} missing caption_en")
        if not sc.get("image_prompt"):
            out.append(f"scene {i} missing image_prompt")
        if sc.get("narration"):
            out.append(f"scene {i} has narration (silent format has no voice)")
    q = (ep.get("end_question") or "").strip()
    if not q:
        out.append("missing end_question")
    elif len(q.split()) > 9 or "الجزء" in q or "انتظروا" in q:
        out.append("end_question too long or talks about a next part")
    if not (ep.get("end_question_en") or "").strip():
        out.append("missing end_question_en")
    # Whether the surprise is actually in the first frame is judged on the image itself
    # by charcheck.py (the prompt is English, the surprise Arabic - text matching is
    # useless here).
    return out


def one_pass(user):
    if not API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set")
    body = json.dumps({
        "system_instruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"response_mime_type": "application/json"},
    }).encode()
    last = None
    for model in MODELS:
        try:
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={API_KEY}",
                data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                out = json.load(r)
            print("standalone script model:", model, flush=True)
            return out["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:  # 503 high demand, 429 quota, ...
            last = e
            print(f"{model} failed: {e}", flush=True)
            time.sleep(10)
    raise RuntimeError(f"all Gemini script models failed: {last}")


def extract_json(txt: str):
    s = txt.strip()
    s = s[s.find("{"): s.rfind("}") + 1]
    return json.loads(s)


def main() -> None:
    premise, data, path = pick_premise()
    user = ("Write one SILENT standalone Basbusa Short now, from this premise only.\n"
            "PREMISE: " + json.dumps(premise, ensure_ascii=False) + "\n"
            "RECENT EPISODES (do not reuse their setting, title shape, first-frame idea or "
            "kind of surprise): " + json.dumps(recent_episodes(), ensure_ascii=False) + "\n"
            "Remember: no voiceover, no spoken narration, 15-22 seconds, ONE visual surprise "
            "that is unmistakable in the first frame, short beat captions in Arabic with the "
            "English under them, the Egyptian place, exactly one orange cat, no part number, "
            "no cliffhanger, no continuation hook.")
    ep, errs = None, None
    for attempt in range(3):
        txt = one_pass(user if attempt == 0 else
                       user + f"\nYour previous answer broke these rules: {errs}. Fix them.")
        try:
            ep = extract_json(txt)
        except Exception as e:
            errs = f"unparseable JSON ({e})"
            print("attempt", attempt + 1, "unparseable:", e, flush=True)
            continue
        errs = problems(ep)
        if not errs:
            break
        print("attempt", attempt + 1, "rule problems:", errs, flush=True)
        ep = None
    if ep is None:
        raise SystemExit(f"standalone script failed the rules after 3 attempts: {errs}")

    # The image model draws from English, so the surprise is attached to scene 1 verbatim.
    se = (ep.get("surprise_en") or "").strip()
    if se and ep.get("scenes"):
        ep["scenes"][0]["image_prompt"] = (
            (ep["scenes"][0].get("image_prompt") or "").strip()
            + " THE FRAME MUST CLEARLY SHOW, large and central and unmistakable in this "
              "first shot: " + se)
    ep["standalone"] = True
    ep["silent"] = True
    ep["part"] = 0
    ep["cliffhanger"] = ""
    ep["premise_id"] = premise["id"]
    ep.setdefault("story_type", "silent_twist")
    ep["opening_line"] = (ep["scenes"][0].get("caption") or "").strip()
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")

    # Premise spent: never hand it to a second episode.
    premise["used_at"] = os.environ.get("PUBLISH_AT") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    st_path = ROOT / os.environ.get("STORY_STATE", "story_state_standalone.json")
    try:
        st = json.loads(st_path.read_text()) if st_path.exists() else {}
    except Exception:
        st = {}
    st["standalone_count"] = int(st.get("standalone_count", 0)) + 1
    for key, val in (("used_settings", premise.get("setting")),
                     ("used_dangers", premise.get("danger_kind")),
                     ("used_titles", ep.get("title"))):
        lst = st.get(key) or []
        lst.append(val)
        st[key] = lst[-10:]
    st["next"] = ""
    st_path.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    print("standalone episode written:", ep.get("title"), "| premise:", premise["id"])


if __name__ == "__main__":
    main()
