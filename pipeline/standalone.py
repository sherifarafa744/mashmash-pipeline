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

SYSTEM = """You write Egyptian-Arabic narration for a SELF-CONTAINED vertical YouTube
Short about Basbusa (بسبوسة), a small female cartoon cat with a blue scarf (feminine
Egyptian grammar; never any other name). Basbusa is an EGYPTIAN STREET CAT: her world
is a real Egyptian place - a Mansoura alley, a Cairo market, the Alexandria corniche,
the tram, a baladi bakery, a baladi wedding. Every story must feel like it could only
happen in Egypt: the place is specific and recognisable, the people and the details
are Egyptian, and the place is part of the problem, not a backdrop. This is a COMPLETE
story in one video: it opens with a problem already happening, turns once, and
resolves inside the same Short. A viewer who has never seen Basbusa must understand
and enjoy it.

Return STRICT JSON only:
{"title": "...", "title_en": "...", "hook_text": "...", "hook_style": "...",
 "opening_line": "...", "beat_scene": 3, "story_type": "standalone",
 "scenes": [{"narration": "...", "narration_en": "...", "image_prompt": "..."}],
 "end_question": "...", "end_question_en": "...", "cliffhanger": ""}

Rules:
- 5 or 6 scenes; the whole Short is 20-32 seconds. Each narration line is ONE spoken
  sentence, Egyptian dialect, at most 14 words.
- Scene 1 opens mid-problem: a danger or a loss already in progress, 4-7 words, no
  question mark, never starting with ليه, never a greeting or a calm introduction.
  The scene 1 image shows that danger happening in the frame.
- ONE goal, ONE obstacle, ONE twist at the beat scene (3 or 4). The story RESOLVES:
  Basbusa wins, fails or pays a price, and the last line closes the story with a
  feeling (relief, warmth, a small lesson) - then it stops. No cliffhanger, no
  "انتظروا", no next part, no promise of continuation, no teaser after the last
  sentence. cliffhanger is always "".
- NO part number anywhere: never write الجزء or any part number in the title, hook,
  narration or title_en.
- Title: the searchable subject first (بسبوسة + the problem or the place), then the
  reason to watch; under 70 characters; 1-2 emojis. title_en: a short English version.
- hook_text: 3-6 Egyptian Arabic words for the first 2.6 seconds, no emojis.
- image_prompt: English visual description, no text in the image. Exactly ONE orange
  cat (Basbusa) in every scene, always wearing her blue scarf; every other cat is
  cream, grey or black and never wears the scarf. Never two orange cats in one scene.
- Use the given premise: its setting, its problem and its kind of danger. Do not
  import places, objects or characters from other stories - the port, docks, chests
  and the cat gang are closed.
- Never frame it as for children (no للأطفال, no kids framing).
- end_question: ONE short Egyptian Arabic question about THIS story that a viewer can
  answer in three words (for example "لو كنت مكانها هتعمل إيه؟" or "إيه أصعب حاجة
  حصلتلك في الشارع؟"). It is text only, shown after the story has ended - it is NOT a
  hook for a next part, never mentions a part or "الجزء", never promises a continuation.
  end_question_en: the same question in one short English sentence.
- Title carries the Egyptian place: the searchable subject includes the real place or
  situation (بسبوسة + المنصورة / سوق العتبة / ترام إسكندرية ...), so the title says
  where the story lives."""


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
    hook = ep.get("hook_text") or ""
    opening = ep.get("opening_line") or (ep.get("scenes") or [{}])[0].get("narration", "")
    scenes = ep.get("scenes") or []
    if not (5 <= len(scenes) <= 6):
        out.append(f"{len(scenes)} scenes (need 5 or 6)")
    for key, val in (("title", title), ("opening", opening), ("hook", hook)):
        if "الجزء" in (val or ""):
            out.append(f"{key} contains الجزء")
    if "انتظروا" in json.dumps(ep, ensure_ascii=False):
        out.append("contains انتظروا (continuation hook)")
    if len(hook.split()) > 7 or not hook:
        out.append(f"hook has {len(hook.split())} words (need 1-7)")
    if opening.strip().endswith("؟") or opening.strip().startswith("ليه"):
        out.append("opener is a question or starts with ليه")
    if ep.get("cliffhanger"):
        out.append("cliffhanger is not empty")
    for i, sc in enumerate(scenes, 1):
        if not sc.get("narration") or not sc.get("image_prompt"):
            out.append(f"scene {i} missing narration or image_prompt")
        if not (sc.get("narration_en") or "").strip():
            out.append(f"scene {i} missing narration_en")
        if len((sc.get("narration") or "").split()) > 14:
            out.append(f"scene {i} narration over 14 words")
    if not ep.get("title_en"):
        out.append("missing title_en")
    q = (ep.get("end_question") or "").strip()
    if not q:
        out.append("missing end_question")
    elif len(q.split()) > 9 or "الجزء" in q or "انتظروا" in q:
        out.append("end_question too long or talks about a next part")
    if not (ep.get("end_question_en") or "").strip():
        out.append("missing end_question_en")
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
    user = ("Write one standalone Basbusa Short now, from this premise only.\n"
            "PREMISE: " + json.dumps(premise, ensure_ascii=False) + "\n"
            "RECENT EPISODES (do not reuse their setting, opener shape, title shape, "
            "art direction or kind of danger): " + json.dumps(recent_episodes(), ensure_ascii=False) + "\n"
            "Remember: a complete story that resolves inside this Short, no part number, "
            "no cliffhanger, no continuation hook, exactly one orange cat.")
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

    ep["standalone"] = True
    ep["part"] = 0
    ep["cliffhanger"] = ""
    ep["premise_id"] = premise["id"]
    ep.setdefault("story_type", "standalone")
    ep.setdefault("opening_line", (ep["scenes"][0]["narration"]).strip())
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
