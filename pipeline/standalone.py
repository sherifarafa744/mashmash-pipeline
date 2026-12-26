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
import json, os, pathlib, re, sys, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mode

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

STORY FIRST, HOOK SECOND (Sherif 2026-12-04, after he could not follow the bakery
episode: he wants GRIPPING AND UNDERSTANDABLE stories, not visual surprises). Every
episode has a clear WANT (what Basbusa is trying to get or save), an OBSTACLE (what goes
wrong or stands in the way), a TURN (the moment things change: she tries something, or
something unexpected helps or hurts) and an ENDING (how it turned out, with a feeling).
A stranger must follow all four from the pictures and captions with no explanation. The
episode reduces to ONE plain sentence: "<who> wants <what>, but <what goes wrong>, so
<what she does>, and <how it ends>". Write that sentence first, then build the scenes
from it. The visual surprise is only the hook of the first frame; it never replaces the
story. A striking image with no want, no obstacle and no ending is a failed episode.

Return STRICT JSON only:
{"story_sentence": "...", "story_sentence_en": "...", "want": "...", "problem": "...",
 "turn": "...", "ending": "...", "clues": ["...", "..."], "open_end": "...", "shock_scene": 3,
 "title": "...", "title_en": "...", "surprise": "...", "surprise_en": "...",
 "scenes": [{"caption": "...", "caption_en": "...", "image_prompt": "...", "shot": "wide", "rival": false, "hold": false, "speaker": "(long episode only)", "narration": "(long episode only: the line spoken)"}, ...],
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
- captions: the STORY is told by on-screen captions (Sherif 2026-12-04, no voiceover): one
  plain Egyptian Arabic sentence per scene, 5-9 words (hard cap 10), that says what is happening
  in that beat so a stranger follows the story from the captions alone ("بسبوسة وعدت
  صاحب الفرن بأول عيش الصبح", "ماسورة المية انفجرت والعجين غرق"). Each caption is one beat
  of the story sentence: want, obstacle, turn, ending. No dialogue, no question.
  caption_en: the same sentence in plain English, at most 8 words.
- CAPTION MUST MATCH THE FRAME (Sherif 2026-12-05): the key event in a caption has to be
  visible in that scene's picture. If a caption says something is lost, flying away or
  broken, that scene's image_prompt shows it gone or in the air, and Basbusa no longer
  has it; if she uses an object, she holds or wears it in the frame. Never let one scene
  contradict another (a scarf that is lost in scene 5 is not worn in scene 5). Name each
  key object in the image_prompt so the artist draws it.
- WORDS: a Ferris wheel is "عجلة" or "عجلة الملاهي", never "الساقية" (that is a water
  wheel) and never "ترام" unless a tram is in the story. Check every Egyptian word names
  the real thing.
- MYSTERY FORMAT (Sherif 2026-12-05, after his reference reel: a mystery with a clue every
  few seconds, a cliffhanger and "Part 2" comments got 30K likes in 20 hours). Every
  episode is a small mystery: line 1 (scene 1's caption) states the LOSS or the PROBLEM
  ("someone stole the market clock's key"), scenes 2.. show 2-3 visible CLUES (an object or
  mark the viewer can see in the picture and point at; list them in "clues"; name each one
  in that scene's image_prompt), a TWIST (the turn: the clue points somewhere unexpected),
  and an OPEN last beat: the final scene lands the twist or a new clue and leaves ONE
  question unanswered ("open_end", one sentence). A cliffhanger or open clue is allowed.
  Do not write "انتظروا", الجزء or a part number: viewers ask for part 2 by themselves.
  The title still stands alone (a stranger gets the whole trouble from it).
- RIVAL: a recurring rival, Ghorab (a sly black crow, never a cat), may be the suspect or
  the red herring. Set "rival": true on every scene where he appears; the artist draws him
  the same way each time. Basbusa stays the only cat in the frame.
- SHOTS: give every scene a "shot", varied, never the same shot twice in a row: one of
  close-up, low-angle, wide, reaction, over-shoulder, detail. Use "reaction" (her shocked
  face) at the twist. "shock_scene" is the 1-based scene number of the twist/reveal.
- LONG EPISODE ONLY (the user message says so): the CHARACTERS SPEAK, like in a cartoon
  mystery (Sherif 2026-12-05): no narrator. Give every scene a "speaker" ("Basbusa" or
  "Ghorab", the only two voices; both must speak, Ghorab at least twice) and a "narration"
  field holding the exact line that character says, in Egyptian Arabic, 8-9 words per line,
  78-88 words in all, and the two HELD BEATS carry the longest lines (9 words) so those
  holds run longest. Basbusa is curious and brave, Ghorab sly and evasive, and the lines
  answer each other as a back-and-forth dialogue with tension rising to the twist ("إنت
  عارف حاجة يا غراب؟"). The scene picture shows the character who is speaking, except on a clue's detail insert,
  where the picture is the clue object alone and the line is spoken over it. Other
  characters stay silent. The spoken line is also the on-screen caption. Keep "caption_en":
  a short English gloss.
- CLUE VISIBILITY (Sherif 2026-12-07, after a frame review found the clues spoken but never
  shown): every line that states or names a clue must have a frame that CONTAINS that clue
  object, large and unmistakable, as the subject of the picture (use "shot": "detail"), never a
  reaction face and never Basbusa's face alone. The three prop-insert shots are spent on this
  story's own clues (the torn bag, the cut rope, the grey feather, the wet footprint), and the
  object named in the line is the thing the frame shows. A clue line whose frame does not
  contain its object is a failure, not a style choice.
- CLUE MAPPING (Sherif 2026-12-08, after a frame review found the clue spoken over a reaction
  face while the insert showed a different beat): a clue line IS the detail shot. Build it that
  way from the start: write the "clues" list first, then give each clue ONE scene whose
  "shot" is "detail" and whose "narration" is the line that names that clue, so the object is
  the subject of the picture and the line is spoken over it. One clue, one line, one detail
  insert, one to one. No other scene's narration may name a clue. A detail insert has no
  character in the picture: nobody is seen saying that line, it is spoken over the object.
- ANY NAMED THING IS A PICTURE (main 2026-12-09, after a frame review found "الفانوس" and
  "حفرتي" spoken over a face): the clues list is not the only source of detail inserts. Any
  line that names a concrete object (a lantern, a bag, a key, a clock) or a place-detail (a
  pit, a rooftop edge, a stair, a doorway) is spoken over a detail insert that shows that
  thing, with no character in the frame. If you cannot give a line its own insert, do not
  name the thing in that line.
- NEVER three face close-ups in a row: after two close-up or reaction shots the third shot
  must change (over-shoulder, wide, low-angle or detail). The middle of a 10-shot episode is
  where a viewer drops off.
- SPEAKER ATTRIBUTION: "speaker" is who SAYS the line, never who is being addressed. A line that
  addresses Basbusa ("يا بسبوسة") is spoken BY Ghorab; a line that addresses Ghorab ("يا غراب")
  is spoken BY Basbusa. Getting it wrong gives a character the other character's voice.
- CAPTION SHAPE (Sherif 2026-12-23): every scene's caption is ONE COMPLETE SENTENCE of 5-9
  words with a subject and a verb, and it is shown WHOLE on screen for that scene's whole window -
  it is never cut into pieces. So a piece of a sentence is a broken caption: "في طين الضفة",
  "الحبل فوق النخيل", "أثر حبل نباتي" are failures even when every word in them is right. Write
  the sentence a viewer can read on its own: who does what, or what happened. No bare noun
  phrase, no two sentences, no question, no dialogue. ONE language only (Arabic is shown;
  caption_en is kept for checks). Every concrete thing the sentence names must be visible in
  that scene's image_prompt.
- Title: under 70 characters, 1-2 emojis, names the Egyptian place where it happens, and
  tells the want or the trouble so a stranger wants to know how it ends. Its SHAPE is
  given in the user message (TITLE SHAPE) and rotates every episode; never use the
  pattern "بسبوسة و<something> في <place>" unless the shape says so. title_en: a short
  English version in the same shape.
- SHOT PLAN FOR THE LONG EPISODE (reel analysis, 10 shots): (a) at least 3 PROP INSERT shots
  ("shot": "detail"): a close picture of a clue object (the key, a footprint, a torn feather,
  the stopped clock) with no character in it, large and sharp, placed right when a line
  mentions it; (b) SHOT / REVERSE-SHOT for the dialogue: when the speaker changes, the next
  picture is the other character (over-shoulder or close-up), so the viewer sees who is talking
  and who reacts; (c) at least 2 "reaction" close-ups of a shocked face; (d) exactly TWO HELD
  BEATS, the two biggest moments (the twist and the final cliffhanger): each is TWO consecutive
  scenes both marked "hold": true that show the SAME framing, same camera and same background,
  with only the expression or pose changed (the artist uses one seed for the pair), so the
  picture dissolves softly and slowly pushes in for about 8 seconds while two lines are spoken.
  Every other scene has "hold": false.
- ACTION IN PROGRESS (Sherif 2026-12-05): when a caption or line states an action (pulling
  the wood, blaming her, apologising, running), that scene's image_prompt shows the action
  happening mid-motion (a paw gripping and pulling the wedge, a cat pointing at her, cats
  bowing their heads), never a static pose. The LAST scene always has its own new picture
  that shows the resolution or the final clue, never a repeat of scene 1.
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


PREMISE_MIN_UNUSED = 3
PREMISE_BATCH = 6
PREMISE_SYSTEM = ("You write story seeds for a silent Egyptian cartoon Short series about Basbusa, a "
                  "street cat. Every seed sits in a real Egyptian place. Reply with strict JSON only.")
# main 2026-12-11: recycling is a last resort, and a recycled seed must be visibly a different
# place, so a premise whose setting or central object appears in the last three published
# episodes is never recycled while any other candidate exists.
_PREMISE_STOP = {"وقت", "اللي", "على", "في", "من", "مع", "قبل", "بعد", "لسه", "كل", "بين",
                 "جنب", "جوه", "بره", "فيه", "فيها", "وكان", "كانت", "حاجة", "الدنيا", "بيت",
                 "البيت", "حوالين", "قدام", "ورا", "تحت", "فوق", "عشان", "بس", "كمان", "زي"}


def _premise_words(text):
    return {w for w in re.split(r"[^\w\u0600-\u06FF]+", text or "")
            if len(w) > 3 and w not in _PREMISE_STOP}


def _premise_avoid_text(n=3):
    """What the last n published episodes were about, plus the settings and dangers just spent."""
    parts = []
    try:
        for line in (ROOT / "episode_log.jsonl").read_text(encoding="utf-8").splitlines()[-n:]:
            try:
                r = json.loads(line)
            except Exception:
                continue
            parts += [r.get("title") or "", r.get("opening_line") or "", r.get("setting") or ""]
    except Exception:
        pass
    try:
        st = json.loads((ROOT / os.environ.get("STORY_STATE", "story_state_standalone.json"))
                        .read_text(encoding="utf-8"))
        parts += (st.get("used_settings") or [])[-n:]
        parts += (st.get("used_dangers") or [])[-1:]
    except Exception:
        pass
    return " ".join(p for p in parts if p)


def _row_world(row):
    return _premise_words(" ".join(str(row.get(k) or "") for k in ("setting", "opening_line", "title")))


def today_rows(day=None):
    """Every episode already built for one UTC day (both slots publish inside the same UTC day).

    main 2026-12-21: the 17:00 Short and the 20:00 long used the same world on the same day,
    Rashid and the mirrors, and the long was titled "Part 1" - so anyone who had watched the
    Short had already seen the end of the story before its beginning. A repeated world inside
    one day is now a rule, checked at script time where a re-ask costs nothing.
    """
    day = day or time.strftime("%Y-%m-%d", time.gmtime())
    rows = []
    try:
        for line in (ROOT / "episode_log.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if (r.get("publish_at") or "")[:10] == day:
                rows.append(r)
    except Exception:
        pass
    return rows


def same_day_world(ep, day=None, share=2):
    """Rule problems: this episode's world is already used in today's other slot.

    Two ways to repeat: the same premise id, or a story whose setting, opening line and title
    share distinctive words with the other slot's. The phrase below is in REASK_WORDS, so the
    script loop asks again rather than failing; if it survives all three attempts the build
    publishes with a flag, because continuity beats a strict review.
    """
    mine = _row_world({"setting": ep.get("setting") or "", "opening_line": ep.get("opening_line") or "",
                       "title": ep.get("title") or ""})
    out = []
    for r in today_rows(day):
        pid = r.get("premise_id")
        if pid and ep.get("premise_id") and pid == ep["premise_id"]:
            out.append(f"same world as today's other slot: premise '{pid}' already built today "
                       f"({r.get('title')})")
            continue
        shared = mine & _row_world(r)
        if len(shared) >= share:
            out.append("same world as today's other slot (" + str(r.get("title")) + "): shares "
                       + ", ".join(sorted(shared)))
    return out


def _premise_call(user: str) -> str:
    """One small Gemini call for premises. Separate from one_pass: the story system prompt is not
    the right instruction for writing seeds."""
    if not API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set")
    body = json.dumps({
        "system_instruction": {"parts": [{"text": PREMISE_SYSTEM}]},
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
            return out["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last = e
            print(f"premise model {model} failed: {e}", flush=True)
            time.sleep(5)
    raise RuntimeError(f"premise models failed: {last}")


def ensure_premises(min_unused: int = PREMISE_MIN_UNUSED, batch: int = PREMISE_BATCH) -> None:
    """main 2026-12-11: keep at least three unused premises on the shelf, and top up to six new
    ones BEFORE a build needs them, so the recycle path never carries a slot on its own. Text
    only, one call, and it can never fail a build: any problem leaves the file as it was."""
    path = ROOT / "premises.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print("premises.json unreadable, skipping the refresh:", e, flush=True)
        return
    premises = data.get("premises") or []
    unused = [p for p in premises if p.get("id") and not p.get("used_at")]
    if len(unused) >= min_unused:
        return
    avoid = _premise_avoid_text()
    user = (f"Write {batch} new premises for the standalone Basbusa series, one JSON object each: "
            '{"id": "short-slug", "setting": "the real Egyptian place and the situation, one Arabic sentence", '
            '"danger_kind": "the kind of danger or problem in Arabic, ending with (طبيعة) or (مفيش خطر جسدي) or '
            '(شرير صغير، مش خطير)", "villain": true or false}. '
            f"{batch} different Egyptian places. None of them may repeat a place or a central object from these "
            f"recent episodes: {avoid}. At least four with no villain. "
            'Reply as strict JSON: {"premises": [...]} and nothing else.')
    try:
        rows = extract_json(_premise_call(user))
        if isinstance(rows, dict):
            rows = rows.get("premises") or []
    except Exception as e:
        print("premise refresh failed:", e, "- the recycle path carries this build", flush=True)
        return
    have = {p.get("id") for p in premises}
    added = []
    for r in rows if isinstance(rows, list) else []:
        try:
            pid = str(r.get("id") or "").strip()[:60]
            setting = str(r.get("setting") or "").strip()
            danger = str(r.get("danger_kind") or "").strip()
        except Exception:
            continue
        if not pid or not setting or not danger or pid in have:
            continue
        have.add(pid)
        added.append({"id": pid, "setting": setting, "danger_kind": danger,
                      "villain": bool(r.get("villain"))})
        if len(added) >= batch:
            break
    if not added:
        print("premise refresh produced nothing usable - the recycle path carries this build", flush=True)
        return
    data["premises"] = premises + added
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PREMISES REFRESHED: {len(added)} new premise(s) written "
          f"({len(unused)} unused before, {len(unused) + len(added)} now): "
          + ", ".join(p["id"] for p in added), flush=True)


def pick_premise():
    path = ROOT / "premises.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    # main 2026-12-21: never hand this slot a world the other slot already used today.
    _today = today_rows()
    _today_ids = {r.get("premise_id") for r in _today if r.get("premise_id")}
    _today_words = set()
    for r in _today:
        _today_words |= _row_world(r)

    def used_today(p):
        return p.get("id") in _today_ids or bool(_premise_words(p.get("setting")) & _today_words)

    for p in data["premises"]:
        if not p.get("used_at") and not used_today(p):
            return p, data, path
    # main 2026-12-11: the pool ran dry and this used to kill the build (the 09Z slot was lost
    # in 30 seconds on exactly this). Continuity beats freshness: recycle the premise used
    # longest ago instead. The writer still sees the recent episodes, so it does not repeat them.
    usable = [p for p in (data.get("premises") or []) if p.get("id") and not used_today(p)]
    if not usable:
        usable = [p for p in (data.get("premises") or []) if p.get("id")]
        if usable:
            print("PREMISE POOL: every premise is already used today - recycling from today's "
                  "worlds rather than losing the slot", flush=True)
    if not usable:
        raise SystemExit("premises.json has no premises at all")
    avoid = _premise_words(_premise_avoid_text())
    fresh = [p for p in usable if not (_premise_words(p.get("setting")) & avoid)]
    oldest = min(fresh or usable, key=lambda p: (p.get("used_at") or ""))
    if not fresh:
        print("PREMISE RECYCLE: every premise overlaps the last three episodes, taking the oldest "
              "anyway rather than losing the slot", flush=True)
    print(f"PREMISE POOL EMPTY: recycling '{oldest.get('id')}' (last used {oldest.get('used_at')}) "
          "- write more premises in premises.json", flush=True)
    return oldest, data, path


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


TITLE_SHAPES = [
    ("question", "a question a viewer wants answered, e.g. مين هينقذ ... في <place>؟"),
    ("exclamation", "an exclamation about the trouble, e.g. الحقوا! ... في <place> 😱"),
    ("statement", "a short plain statement of what Basbusa does, starting with a verb, e.g. بسبوسة بتنقذ ... في <place>"),
    ("contrast", "a contrast or stakes line, e.g. ... بس ... في <place>"),
    ("countdown", "a ticking-clock line, e.g. ... قبل ما ... في <place>"),
]


def title_shape():
    try:
        n = sum(1 for _ in open(ROOT / "episode_log.jsonl", encoding="utf-8"))
    except Exception:
        n = 0
    return TITLE_SHAPES[n % len(TITLE_SHAPES)]


SOFT_WORDS = ("(soft)", "over 30 words", "over 40 words", "uses ترام", "uses ساقية", "caption too long", "caption over",
              "speaker attribution", "clue mapping", "object mapping",
              "caption_en over", "end_question too long", "title opens with the same word",
              "100-character", "different shots", "nearly the same picture")

# Main 2026-12-09: a problem worth another ask, but never worth the slot. The script loop
# re-asks while one of these is open and, if it survives all three attempts, still publishes
# the best attempt with its flag (continuity beats strict review).
REASK_WORDS = ("face close-ups in a row", "same world as today's other slot")


def is_soft(err: str) -> bool:
    return any(w in err for w in SOFT_WORDS)


def is_reask(err: str) -> bool:
    return any(w in err for w in REASK_WORDS)


def _unnamed_clues(errs) -> int:
    """How many mystery clues an attempt never names in a spoken line (main 2026-12-10: when
    choosing the attempt to publish, prefer one that SAYS each clue over one that only shows it).
    A soft preference: it never triggers a rework and never holds a slot."""
    return sum(1 for e in errs if "is never named in a spoken line" in e)


# main 2026-12-10, after the channel review of the 18Z episode: the single-word captions that
# name a concrete thing have to name something the frame actually holds. "الزيتون" ran over a
# gold hand. This is the show's frameable vocabulary with the English words that count as "that
# thing is in this picture"; a caption word outside it is left alone (an abstract word like
# "جريمتك" cannot be checked against a prompt, and guessing would mangle the line).
FRAME_OBJECTS = {
    "فانوس": "lantern lamp", "شنطة": "bag satchel", "كيس": "bag sack", "مفتاح": "key",
    "خريطة": "map", "صندوق": "chest box", "ساعة": "clock watch", "جزمة": "shoe boot",
    "مرايا": "mirror", "خيط": "thread string", "شمعة": "candle", "تاج": "crown",
    "سلسلة": "chain", "حبل": "rope", "قفل": "lock", "كوباية": "cup glass",
    "طبق": "plate", "سكين": "knife blade", "كرسي": "chair", "طرابيزة": "table",
    "ترابيزة": "table", "سلم": "ladder stairs", "باب": "door", "شباك": "window",
    "عجلة": "wheel", "عربية": "cart", "خاتم": "ring", "دبلة": "ring",
    "دهب": "gold golden", "فلوس": "money coins", "جوهرة": "jewel gem",
    "جواهر": "jewels gems", "تمثال": "statue", "ورقة": "paper", "كتاب": "book",
    "قلم": "pen pencil", "سيف": "sword", "سجادة": "carpet rug", "بطانية": "blanket",
    "شمسية": "umbrella", "زيتون": "olive", "زيت": "oil", "مية": "water",
    "نار": "fire flame", "سماء": "sky", "شمس": "sun", "قمر": "moon",
    "نجمة": "star", "ريشة": "feather", "زجاج": "glass shard", "نحاس": "brass copper",
    "حجر": "stone", "تراب": "dust dirt", "طين": "mud clay", "عضم": "bone",
    "قصر": "palace", "جامع": "mosque", "برج": "tower", "سوق": "market",
    "دكان": "shop store", "محل": "shop store", "خان": "khan", "حارة": "alley",
    "شارع": "street", "ميدان": "square", "سطح": "roof rooftop", "حيطة": "wall",
    "أرضية": "floor", "سقف": "ceiling", "حفرة": "hole pit", "نفق": "tunnel",
    "بوابة": "gate", "بير": "well", "فستان": "dress", "طرحة": "veil scarf",
    "قماش": "fabric cloth", "بلونة": "balloon", "شجرة": "tree branch",
    "غصن": "branch", "عش": "nest", "قفص": "cage", "مقص": "scissors",
    "طوبة": "brick", "رمل": "sand", "بحر": "sea", "نهر": "river",
}
_AR_PREFIXES = ("وال", "بال", "فال", "كال", "ولل", "لل", "ال", "و", "ف", "ب", "ل", "ك")


def _split_prefix(tok):
    """("الزيتون") -> ("ال", "زيتون"): the clitic stays in front of whatever replaces the stem."""
    for p in _AR_PREFIXES:
        if tok.startswith(p) and len(tok) - len(p) > 2:
            return p, tok[len(p):]
    return "", tok


def _root_overlap(a, b):
    """Crude Arabic closeness: how many three-letter runs two words share (زيتون / زيت)."""
    if len(a) < 3 or len(b) < 3:
        return 0
    ta = {a[i:i + 3] for i in range(len(a) - 2)}
    tb = {b[i:i + 3] for i in range(len(b) - 2)}
    return len(ta & tb)


def _frame_objects_in(prompt):
    """The frameable objects a scene's own image_prompt says are in the picture."""
    p = (prompt or "").lower()
    out = []
    for ar, aliases in FRAME_OBJECTS.items():
        if any(a in p for a in aliases.split()):
            out.append(ar)
    return out


def fix_caption_frames(ep):
    """main 2026-12-10: a caption word that names something the frame does not hold is a lie on
    screen. For each scene, a concrete caption word whose object the scene's own image_prompt
    does not mention is swapped for an object that prompt does mention, keeping the Arabic
    article/clitic. Text only: no new images, no rework, never a failure - an unswappable word is
    left exactly as written. On a narrated episode the caption IS the spoken line, so narration
    moves with it and the voice still says what the screen shows."""
    scenes = ep.get("scenes") or []
    swaps = []
    for i, sc in enumerate(scenes, 1):
        text = (sc.get("caption") or "").strip()
        if not text:
            continue
        prompt = sc.get("image_prompt") or ""
        present = _frame_objects_in(prompt)
        if not present:
            continue
        for tok in re.findall(r"[\w\u0600-\u06FF]+", text):
            prefix, stem = _split_prefix(tok)
            aliases = FRAME_OBJECTS.get(stem)
            if not aliases:
                continue
            p = prompt.lower()
            if any(a in p for a in aliases.split()):
                continue  # the frame really does hold it
            # main 2026-12-11: only a RELATED word may replace it. The first version took the
            # nearest available object even with no relation at all, and swapped "البحر" for
            # "العربية" in a fishing-harbour episode. No relation, no swap: the word stays.
            ranked = sorted(present, key=lambda c: -_root_overlap(stem, c))
            target = ranked[0]
            if target == stem or _root_overlap(stem, target) == 0:
                continue
            new_tok = prefix + target
            pat = rf"(?<![\w\u0600-\u06FF]){re.escape(tok)}(?![\w\u0600-\u06FF])"
            if not re.search(pat, text):
                continue
            text = re.sub(pat, new_tok, text, count=1)
            sc["caption"] = text
            if (sc.get("narration") or "").strip():
                sc["narration"] = re.sub(pat, new_tok, sc["narration"], count=1)
            swaps.append((i, tok, new_tok))
            break  # one swap per scene: the line stays as close to the writer's as possible
    if swaps:
        print("caption/frame mismatch fixed:", ", ".join(f"scene {i} {a} -> {b}" for i, a, b in swaps), flush=True)
    return ep


def vary_insert_framing(ep):
    """main 2026-12-10: two detail inserts in a row that describe the same object read as one
    repeated extreme close-up (the gold hand twice through the middle of the 18Z episode). When
    adjacent inserts describe the same thing, the second is framed in context - still the object
    alone, but the surface and place around it visible - so the pair reads as two pictures."""
    scenes = ep.get("scenes") or []
    varied = []
    for i in range(len(scenes) - 1):
        a, b = scenes[i], scenes[i + 1]
        if (a.get("shot") or "").strip().lower() != "detail":
            continue
        if (b.get("shot") or "").strip().lower() != "detail":
            continue
        wa = {w for w in re.split(r"[^a-z]+", (a.get("image_prompt") or "").lower()) if len(w) > 3}
        wb = {w for w in re.split(r"[^a-z]+", (b.get("image_prompt") or "").lower()) if len(w) > 3}
        if not wa or not wb:
            continue
        if len(wa & wb) / len(wa | wb) >= 0.5:
            b["frame_variant"] = "context"
            varied.append(i + 2)
    if varied:
        print(f"insert framing varied on scene(s) {varied}: same object as the insert before it", flush=True)
    return ep


def fix_speakers(ep):
    """Sherif 2026-12-07: the speaker label must follow who actually says the line. A line that
    addresses Basbusa by name is Ghorab's, and one that addresses Ghorab is Basbusa's."""
    fixed = 0
    for sc in ep.get("scenes") or []:
        nar = (sc.get("narration") or "").strip()
        spk = sc.get("speaker")
        if not nar or spk not in ("Basbusa", "Ghorab"):
            continue
        if "يا بسبوسة" in nar and spk == "Basbusa":
            sc["speaker"] = "Ghorab"
            fixed += 1
        elif "يا غراب" in nar and spk == "Ghorab":
            sc["speaker"] = "Basbusa"
            fixed += 1
    if fixed:
        print(f"speaker attribution fixed on {fixed} line(s)", flush=True)
    return ep


# main 2026-12-15: words that are never a clue on their own - particles, pronouns, question
# words and the interjections that turn up in dialogue. A clue built only from these cannot be
# drawn in a frame, so the detail insert has to illustrate something else.
CLUE_STOPWORDS = {
    "لأ", "لا", "بس", "نعم", "آه", "ايه", "إيه", "ده", "دي", "دا", "هو", "هي", "أنا", "انا",
    "انت", "أنت", "في", "فى", "من", "على", "علي", "عن", "إن", "ان", "أن", "انه", "إنه",
    "كده", "كدا", "يعني", "يعنى", "ليه", "ازاي", "إزاي", "هل", "مين", "فين", "امتى", "إمتى",
    "يا", "و", "ثم", "لكن", "لو", "عشان", "علشان", "بعد", "قبل", "دلوقتي", "هنا", "هناك",
    "كان", "كانت", "هو", "هي", "كل", "شيء", "حاجة", "حاجه", "اللي", "اللى", "بس", "برضه",
    "طيب", "خلاص", "مش", "لأ", "أيوه", "ايوه", "بلى", "ولا", "أو", "او",
}


def _clue_frame_problem(clue: str, scenes: list):
    """Why this clue cannot be drawn, or None when it can.

    Two rules, cheapest first:
    1. A clue whose every word is a particle/pronoun/interjection is a dialogue word, not an
       object: 'لأ' and 'بس' have no picture. Rejected outright.
    2. When the clue's head word is in the frameable vocabulary, the scene that carries it must
       actually mention that object in its image_prompt. A clue whose object is never in any
       frame is spoken over something else, which is the defect the review saw.
    A clue outside the vocabulary that is a real noun phrase passes rule 1 and is left alone:
    guessing an Arabic-to-English picture match for every possible object would mangle good
    clues, and this check must never be the reason a slot is lost."""
    # keep short tokens: "لأ" is two letters and is exactly the case this rule exists for
    toks = [t for t in re.findall(r"[\w\u0600-\u06FF]+", clue or "") if not t.isdigit()]
    if not toks:
        return f"clue '{clue}' is empty: name the thing the viewer can see"
    stems = [_split_prefix(t)[1] for t in toks]
    if all((t in CLUE_STOPWORDS or s_ in CLUE_STOPWORDS) for t, s_ in zip(toks, stems)):
        return (f"clue '{clue}' is a dialogue word, not something a frame can show: "
                "name the object the viewer can point at")
    framed = [s_ for s_ in stems if s_ in FRAME_OBJECTS]
    if framed:
        prompts = " ".join((sc.get("image_prompt") or "").lower() for sc in scenes)
        if not any(any(a in prompts for a in FRAME_OBJECTS[s_].split()) for s_ in framed):
            return (f"clue '{clue}' names {framed[0]} but no scene's picture contains it: "
                    "put that object in the frame that speaks the line")
    return None


def _clue_words(clue):
    return [w for w in re.split(r"[^\w\u0600-\u06FF]+", clue or "") if len(w) > 2]


# Main 2026-12-09, after a frame review: the clue list is not the only source of detail
# inserts. A line that names a concrete object ("الفانوس" at 21s) or a place-detail
# ("حفرتي" at 25.5s) was spoken over a face. This is the show's own vocabulary of things
# and place parts; a line that carries one of these words is a picture line.
CONCRETE = (
    "فانوس", "شنطة", "كيس", "مفتاح", "خريطة", "صندوق", "ساعة", "جزمة", "مرايا", "خيط",
    "شمعة", "تاج", "سلسلة", "حبل", "قفل", "كوباية", "طبق", "سكين", "كرسي", "طرابيزة",
    "ترابيزة", "سلم", "باب", "شباك", "شبكة", "عجلة", "عربية", "توك", "دبلة", "دهب",
    "فلوس", "جواهر", "جوهرة", "تمثال", "ورقة", "كتاب", "قلم", "سيف", "سجادة", "بطانية",
    "شمسية", "خاتم", "أسورة", "حلق", "عقد", "برنية", "زير", "طاجن", "صينية", "كنكة",
    "فستان", "طرحة", "بلونة", "قماش", "سطوح", "سطح", "حارة", "شارع", "ميدان", "دكان",
    "محل", "خان", "سوق", "كورنيش", "مينا", "رصيف", "درج", "سور", "بير", "قصر", "جامع",
    "برج", "حمام", "مطبخ", "أوضة", "اوضة", "بلكونة", "شرفة", "قبو", "سرداب", "نفق",
    "حفرة", "خندق", "بوابة", "سقف", "حيطة", "حيط", "أرضية", "سارية", "زينة",
)
_OBJ = re.compile(r"(?:^|[\s،:؛!؟\"'()\[\]])(?:و|ف|ب|ل|ك)?(?:ال)?(" + "|".join(CONCRETE) + ")")


def _objects_in(text):
    """Concrete objects / place-details a line names, in order of appearance."""
    out = []
    for m in _OBJ.finditer(text or ""):
        w = m.group(1)
        if w not in out:
            out.append(w)
    return out


def _clue_hits(clue, scenes):
    """(score, scene_no) for every scene whose narration names this clue, best match first.

    The loss line in scene 1 often mentions the object too ("السمك اختفى"), so a hit is scored
    by how many of the clue's own words it carries and the best match wins; the earliest wins
    a tie."""
    words = _clue_words(clue)
    if not words:
        return []
    need = max(1, (len(words) * 3 + 4) // 5)
    hits = []
    for i, sc in enumerate(scenes, 1):
        nar = sc.get("narration") or ""
        score = sum(1 for w in words if w in nar)
        if score >= need:
            hits.append((score, i))
    hits.sort(key=lambda x: (-x[0], x[1]))
    return hits


def fix_clue_mapping(ep):
    """Sherif 2026-12-08, after a frame review: a clue line must BE the detail insert.

    The clues lived in dialogue lines paired with reaction shots, so the insert ended up
    illustrating a different beat and the clue was spoken over a face. Here each clue's line
    takes the detail shot and the scene that held it takes that line's old shot, so the shot
    plan keeps its shape and the clue count does not change. One clue, one line, one insert."""
    scenes = ep.get("scenes") or []
    clues = [c for c in (ep.get("clues") or []) if (c or "").strip()]
    if not scenes or not clues:
        return ep
    detail = [i for i, sc in enumerate(scenes, 1) if (sc.get("shot") or "").strip().lower() == "detail"]
    moved = []
    for clue in clues[:3]:
        hits = _clue_hits(clue, scenes)
        if not hits:
            continue
        target = hits[0][1]
        if (scenes[target - 1].get("shot") or "").strip().lower() == "detail":
            continue
        # never steal a detail shot from a scene that names another clue itself
        donor = None
        for d in detail:
            if d == target:
                continue
            if any(_clue_hits(c, [scenes[d - 1]]) for c in clues):
                continue
            donor = d
            break
        old_shot = (scenes[target - 1].get("shot") or "").strip() or "close-up"
        scenes[target - 1]["shot"] = "detail"
        if donor:
            shots = [(sc.get("shot") or "").strip().lower() for sc in scenes]
            repl = old_shot
            prev_s = shots[donor - 2] if donor >= 2 else ""
            next_s = shots[donor] if donor < len(scenes) else ""
            if repl.lower() in (prev_s, next_s):
                repl = "over-shoulder" if "over-shoulder" not in (prev_s, next_s) else "low-angle"
            scenes[donor - 1]["shot"] = repl
            detail[detail.index(donor)] = target
        else:
            detail.append(target)
        moved.append((target, donor))
    # Main 2026-12-09: the clue list is not the whole job. Any line that names a concrete
    # object or a place-detail takes a detail insert as well, by the same donor swap, so the
    # shot plan keeps its shape and the detail count never grows. A scene that names another
    # clue, or a scene whose line names an object of its own, is never used as the donor.
    detail_now = [i for i, sc in enumerate(scenes, 1) if (sc.get("shot") or "").strip().lower() == "detail"]
    for i, sc in enumerate(scenes, 1):
        if (sc.get("shot") or "").strip().lower() == "detail":
            continue
        if not _objects_in(sc.get("narration") or ""):
            continue
        donor = None
        for d in detail_now:
            if d == i:
                continue
            dsc = scenes[d - 1]
            if _objects_in(dsc.get("narration") or ""):
                continue
            if any(_clue_hits(c, [dsc]) for c in clues):
                continue
            donor = d
            break
        if donor is None:
            continue
        old_shot = (sc.get("shot") or "").strip() or "close-up"
        sc["shot"] = "detail"
        shots = [(x.get("shot") or "").strip().lower() for x in scenes]
        prev_s = shots[donor - 2] if donor >= 2 else ""
        next_s = shots[donor] if donor < len(scenes) else ""
        repl = old_shot
        if repl.lower() in (prev_s, next_s):
            repl = "over-shoulder" if "over-shoulder" not in (prev_s, next_s) else "low-angle"
        scenes[donor - 1]["shot"] = repl
        detail_now[detail_now.index(donor)] = i
        moved.append((i, donor))
    if moved:
        print("clue mapping: object/clue line moved onto the detail insert at scene(s)",
              [m[0] for m in moved], flush=True)
    return ep


CAPTION_PARTICLES = ("في", "من", "على", "الى", "إلى", "مع", "عن", "بين", "عند", "قبل", "بعد",
                      "فوق", "تحت", "و", "او", "أو", "اللي", "زي", "عشان", "لما")


def caption_problems(ep):
    """Captions that are not a complete, readable line (main 2026-12-22).

    Two captions published burned into the picture were broken - "مقطوع تسقط الهواية" and
    "محفورة بإيد النمور". These are the mechanical faults a string can prove: a line too short to
    be a sentence, a line that stops on a particle or a conjunction, and a line that repeats a
    word. Meaning is not decidable here: "محفورة بإيد النمور" is grammatical and still nonsense, so
    that class needs a review call, not a rule.
    """
    out = []
    for i, sc in enumerate(ep.get("scenes") or [], 1):
        cap = (sc.get("caption") or sc.get("narration") or "").strip()
        if not cap:
            continue
        words = cap.split()
        if len(words) < 3:
            out.append(f"scene {i} caption is a fragment, not a sentence: {cap!r} (soft)")
            continue
        # main 2026-12-23: the silent Short shows one whole sentence per scene, so a three-word
        # caption is a piece of a sentence, not a beat ("في طين الضفة", "الحبل فوق النخيل"). A
        # question can be shorter and still be a whole line ("مين هيمسك الحبل للأخر؟").
        if len(words) < 4 and not cap.strip().endswith("؟"):
            out.append(f"scene {i} caption is too short to be a full sentence: {cap!r} (soft)")
        last = words[-1].strip(".,!?،؛:")
        if last in CAPTION_PARTICLES:
            out.append(f"scene {i} caption stops on a particle: {cap!r} (soft)")
        low = [w.strip(".,!?،؛:").lower().removeprefix("ال") for w in words
               if len(w.strip(".,!?،؛:")) > 2]
        if len(low) != len(set(low)):
            out.append(f"scene {i} caption repeats a word: {cap!r} (soft)")
    return out


CAPTION_REVIEW_PROMPT = """These are the on-screen captions of one Arabic cartoon Short, one per
scene, in order, each with the description of its own picture. Some captions are broken: a
fragment with no verb, two verbs jammed together, a line that reads as nonsense in Egyptian
Arabic. Some name something the picture does not show.

For each caption answer two things:
1. bad: the scene numbers whose caption is not a COMPLETE, understandable Egyptian Arabic
   sentence a viewer can read on screen - it needs a subject and a verb and it must say what
   happens in that beat. A line may be short and still complete ("الريشة وقعت").
2. missing: for a caption that NAMES a concrete thing (an object, an animal, a person, a
   place-detail) that its own picture description does not show, the scene number and the thing
   named. Only what the picture shows may be named. Different words for the same thing are fine.
Reply STRICT JSON only: {"bad": [scene numbers], "missing": {"<scene>": ["thing", ...]}}
"""


def _caption_review_rows(ep):
    """(bad scene numbers, {scene: [named things the picture does not show]}) from one text call.

    main 2026-12-23: the same call now also compares each caption to its own image description,
    because a caption naming what the frame does not hold is a lie on screen ("الحبل فوق النخيل"
    over a picture of a rope and a cat). One text call, no image, no extra spend."""
    if os.environ.get("CAPTION_REVIEW", "1") == "0":
        return [], {}
    caps = []
    for i, sc in enumerate(ep.get("scenes") or [], 1):
        cap = (sc.get("caption") or sc.get("narration") or "").strip()
        if not cap:
            continue
        pic = re.sub(r"\s+", " ", (sc.get("image_prompt") or "").strip())[:600]
        caps.append(f"{i}: caption: {cap}\n   picture: {pic}")
    if not caps:
        return [], {}
    text = _premise_call(CAPTION_REVIEW_PROMPT + "\n" + "\n".join(caps))
    d = json.loads(text[text.find("{"): text.rfind("}") + 1])
    bad = []
    for i in d.get("bad") or []:
        try:
            bad.append(int(i))
        except Exception:
            pass
    missing = {}
    for k, v in (d.get("missing") or {}).items():
        try:
            sn = int(k)
        except Exception:
            continue
        if isinstance(v, list) and v:
            missing[sn] = [str(x) for x in v]
    return bad, missing


def caption_review(ep):
    """Captions a model judge says are not readable, or that name what their frame lacks.

    The mechanical rules in caption_problems cannot see meaning, and both lines that published
    broken - "مقطوع تسقط الهواية", "محفورة بإيد النمور" - are grammatical strings. This is one small
    text call over the captions: no image, no extra spend. It is a SOFT problem, so it re-asks,
    and an outage or a bad answer never costs the slot.
    """
    try:
        bad, missing = _caption_review_rows(ep)
    except Exception as e:
        print("caption review skipped:", e, flush=True)
        return []
    out = [f"scene {int(i)} caption is not a complete readable line (soft)" for i in bad]
    out += [f"scene {sn} caption names {', '.join(v)} but its picture does not show it (soft)"
            for sn, v in sorted(missing.items())]
    return out


REWRITE_PROMPT = """Rewrite the on-screen captions of one Arabic cartoon Short so that each one is
a COMPLETE Egyptian Arabic sentence naming only what its own picture shows.

For every scene below: keep the beat the caption tells, drop or replace anything its picture does
not show, and return ONE sentence of 5-9 words with a subject and a verb, plain Egyptian Arabic,
no question, no dialogue, no part numbers. Also return the same sentence in plain English, 5-9
words, as caption_en.
Reply STRICT JSON only: {"scenes": [{"scene": 1, "caption": "...", "caption_en": "..."}, ...]}
"""


def fix_caption_missing(ep):
    """Repair captions the review says are unreadable or name what their frame lacks.

    main 2026-12-23: "أي اسم/شيء مذكور فيه لازم يكون موجود في وصف صورة المشهد - لو لأ، يتصلح أو
    يتشال". One rewrite call, one re-check, and a caption that still fails is taken off the screen
    (an empty caption shows nothing, which is honest) and recorded in ep["caption_flag"] for the
    review. Text only: no images, no rework, never a failure.
    """
    if os.environ.get("CAPTION_FIX", "1") == "0":
        return ep
    # main 2026-12-23, from the 18Z review: the long's captions were broken sentences too, so the
    # same rule runs on both slots. On a narrated episode the caption IS the spoken line, so the
    # rewrite moves the narration with it and keeps the speaker; a line that still fails is flagged
    # and never removed, because removing it would desync the voice.
    try:
        bad, missing = _caption_review_rows(ep)
    except Exception as e:
        print("caption fix skipped:", e, flush=True)
        return ep
    todo = sorted(set(bad) | set(missing))
    scenes = ep.get("scenes") or []
    rows = []
    for sn in todo:
        if not 1 <= sn <= len(scenes):
            continue
        sc = scenes[sn - 1]
        why = []
        if sn in bad:
            why.append("not a complete readable sentence")
        if missing.get(sn):
            why.append("names " + ", ".join(missing[sn]) + " which the picture does not show")
        pic = re.sub(r"\s+", " ", (sc.get("image_prompt") or "").strip())[:600]
        rows.append(f'{sn}: caption: {(sc.get("caption") or "").strip()}\n'
                    f'   why: {"; ".join(why)}\n   picture: {pic}')
    if not rows:
        return ep
    try:
        text = _premise_call(REWRITE_PROMPT + "\n" + "\n".join(rows))
        new = json.loads(text[text.find("{"): text.rfind("}") + 1]).get("scenes") or []
    except Exception as e:
        print("caption rewrite skipped:", e, flush=True)
        return ep
    fixed = []
    for r in new:
        if not isinstance(r, dict):
            continue
        try:
            sn = int(r.get("scene"))
        except Exception:
            continue
        cap = (r.get("caption") or "").strip()
        en = (r.get("caption_en") or "").strip()
        if not (1 <= sn <= len(scenes)) or not cap:
            continue
        words = cap.split()
        if not 4 <= len(words) <= 10 or words[-1].strip(".,!?،؛:") in CAPTION_PARTICLES:
            continue
        scenes[sn - 1]["caption"] = cap
        if en:
            scenes[sn - 1]["caption_en"] = en
        if (scenes[sn - 1].get("narration") or "").strip():
            scenes[sn - 1]["narration"] = cap
        fixed.append(sn)
    if fixed:
        print("caption rewritten to fit its frame:",
              ", ".join(f"scene {i}" for i in fixed), flush=True)
    try:
        bad2, missing2 = _caption_review_rows(ep)
    except Exception:
        bad2, missing2 = [], {}
    left = sorted(set(bad2) | set(missing2))
    if left and not mode.is_speaking():
        # main 2026-12-26: this used to EMPTY the caption ("caption removed (could not be made to
        # match its frame)"). The 26 Dec 09Z Short then published with captions on 2 of its 5
        # scenes and the story could not be followed without sound. A scene keeps its sentence:
        # capmatch rewrites it against the FINAL frame later, and anything still wrong is flagged
        # there. An empty scene is the one outcome the review cannot repair.
        print("caption kept for the frame pass (it could not be matched here):",
              ", ".join(f"scene {i}" for i in left), flush=True)
    if left:
        ep["caption_flag"] = [f"scene {sn}" for sn in left]
    return ep


LONG_WORDS = (65, 90)  # spoken words that give the long slot 35-40s of voice at ~1.85 words/s


def long_length_problems(ep, long_slot=None):
    """The long slot's script must carry enough words to fill 35-40 seconds of voice.

    main 2026-12-22: the 18Z build wrote 50 spoken words, the voice came back at 24.1s, and the
    build died at gen_voice on VOICE LENGTH STOP - 14 minutes in, with no time left to rebuild
    before the slot. The band that stopped it lives at the end of the build; the word count that
    decides it is known here, at script time, where a re-ask costs one text call. Asking for more
    words, never fewer: the slot wants about 40 seconds of voice, and 50 words cannot fill it.
    """
    if long_slot is None:
        long_slot = mode.is_long()
    if not long_slot:
        return []
    words = sum(len((sc.get("narration") or "").split()) for sc in ep.get("scenes") or [])
    low, high = LONG_WORDS
    if words < low:
        return [f"long-slot script has {words} spoken words; the voice would come out short of "
                f"the 35-40s band (needs {low}-{high} words) (soft)"]
    if words > high:
        return [f"long-slot script has {words} spoken words; the voice would run long for the "
                f"35-40s band (needs {low}-{high} words) (soft)"]
    return []


ARABIC_TITLE_MAX = 55
TITLE_PAIR_MAX = 100


def title_shape_problems(ep, part_no=None):
    """The Arabic title must be short enough for the English half, and name the place.

    main 2026-12-22: the 18Z title came out 56 characters of Arabic, the Arabic + English pair
    was 135, and the English half was dropped to fit - so the published title had no English at
    all. Asking for a short Arabic title here, where a re-ask costs one text call, keeps both
    halves. And the place: the checklist wants the Egyptian place in the title, so it is asked for
    at the same moment instead of being flagged after the build.
    """
    out = []
    title = (ep.get("title") or "").strip()
    if len(title) > ARABIC_TITLE_MAX:
        out.append(f"Arabic title is {len(title)} characters; keep it to {ARABIC_TITLE_MAX} so the "
                   f"English half and the part marker still fit in 100 (soft)")
    english = (ep.get("title_en") or "").strip()
    size = len(title) + len(" | ") + len(english)
    if title and english and size > TITLE_PAIR_MAX:
        out.append(f"bilingual title is {size} characters; shorten both phrases to fit "
                   f"{TITLE_PAIR_MAX} including separators and part markers (soft)")
    import upload
    if not upload.complete_title_pair(title, english, part_no):
        out.append("the title needs two complete halves naming Basbusa and the correct part markers (soft)")
    place = upload.title_place(ep.get("setting"))
    expected = place[0] if place else None
    if expected and expected not in title:
        out.append(f"name the premise's Egyptian place ({expected}) in the Arabic title (soft)")
    elif not expected:
        import playbook
        places = ((playbook.load().get("place") or {}).get("examples") or [])
        if not any(pl in title for pl in places):
            out.append("the Arabic title names no Egyptian place (soft)")
    return out


def problems(ep):
    out = []
    title = ep.get("title") or ""
    try:  # never two titles in a row that open the same way (bakery/Ferris wheel both: "بسبوسة و...")
        prev = [r.get("title") or "" for r in recent_episodes(2)]
        if mode.long_part() != 2 and prev and title.split() and prev[-1].split() and title.split()[0].lstrip("و") == prev[-1].split()[0].lstrip("و"):
            out.append("title opens with the same word as the previous episode's title: change the shape")
    except Exception:
        pass
    scenes = ep.get("scenes") or []
    lo_n, hi_n = (10, 10) if mode.is_long() else (5, 5)
    if not (lo_n <= len(scenes) <= hi_n):
        out.append(f"{len(scenes)} scenes (need {lo_n}" + (f"-{hi_n})" if hi_n != lo_n else ")"))
    if not (2 <= len(ep.get("clues") or []) <= 3):
        out.append("need 2-3 visible clues in 'clues'")
    # main 2026-12-15, after the review kept reporting it: a clue is a THING IN THE PICTURE the
    # viewer can point at, never a word from the dialogue. A clue made only of particles ("لأ",
    # "بس", "يعني") cannot be drawn, so the insert shows something else and the mystery stops
    # making sense. Re-asked at script time, where a bad clue costs one text attempt.
    for clue in [c for c in (ep.get("clues") or []) if (c or "").strip()]:
        bad = _clue_frame_problem(clue, scenes)
        if bad:
            out.append(bad)
    if not (ep.get("open_end") or "").strip():
        out.append("missing open_end (the unanswered last question)")
    try:
        if not (1 <= int(ep.get("shock_scene") or 0) <= len(scenes)):
            out.append("shock_scene must be a scene number")
    except Exception:
        out.append("shock_scene must be a number")
    if mode.is_speaking():
        spk = [sc.get("speaker") for sc in scenes]
        if "Basbusa" not in spk or spk.count("Ghorab") < (2 if mode.is_long() else 1):
            out.append("both speakers must talk (Basbusa and Ghorab, Ghorab at least twice)")
    pn = mode.long_part()
    if mode.is_long():  # shot plan (soft: published with a flag, never costs a slot)
        shots_l = [(sc.get("shot") or "").lower() for sc in scenes]
        if shots_l.count("detail") < 3:
            out.append("needs at least 3 detail (prop insert) shots (soft)")
        if shots_l.count("reaction") < 2:
            out.append("needs at least 2 reaction close-ups (soft)")
        holds = [i for i, sc in enumerate(scenes) if sc.get("hold")]
        if not (len(holds) == 4 and holds[1] == holds[0] + 1 and holds[3] == holds[2] + 1):
            out.append("needs exactly two held beats of two consecutive 'hold' scenes (soft)")
        for clue in [c for c in (ep.get("clues") or []) if (c or "").strip()][:3]:
            hits = _clue_hits(clue, scenes)
            if not hits:
                out.append(f"clue mapping: clue '{clue}' is never named in a spoken line (soft)")
                continue
            best = hits[0][1]
            if (scenes[best - 1].get("shot") or "").lower() != "detail":
                out.append(f"clue mapping: clue '{clue}' is named in scene {best}, a "
                           f"{(scenes[best - 1].get('shot') or '?')} shot - the line that names a "
                           "clue must be the detail insert (soft)")
        for i, sc in enumerate(scenes, 1):  # main 2026-12-09: any named thing is a picture
            if (sc.get("shot") or "").lower() == "detail":
                continue
            objs = _objects_in(sc.get("narration") or "")
            if objs:
                out.append(f"object mapping: scene {i} names '{objs[0]}' but is a "
                           f"{(sc.get('shot') or '?')} shot - a line that names an object or a "
                           "place-detail must be the detail insert (soft)")
    hold_flags = [bool(sc.get("hold")) for sc in scenes]
    shots = [(sc.get("shot") or "").lower() for sc in scenes]
    if any(not x for x in shots) or any(a == b and not (hold_flags[k] and hold_flags[k + 1]) for k, (a, b) in enumerate(zip(shots, shots[1:]))):
        out.append("every scene needs a shot, never the same shot twice in a row (soft)")
    run = worst = 0
    for s in shots:
        run = run + 1 if s in ("close-up", "reaction") else 0
        worst = max(worst, run)
    if worst >= 3:  # Sherif 2026-12-08: the middle of the long episode was all the same two faces
        out.append("three face close-ups in a row: vary the shots so the middle is not the same two "
                   "faces (re-ask, then publish)")
    for k in ("story_sentence", "story_sentence_en", "want", "problem", "turn", "ending"):
        if not (ep.get(k) or "").strip():
            out.append(f"missing {k} (every episode has a want, an obstacle (problem), a turn and an ending)")
    blob = json.dumps(ep, ensure_ascii=False)
    if ("ساقية" in blob or "الساقية" in blob) and any(w in blob.lower() for w in ("ferris", "عجلة")):
        out.append("uses ساقية (a water wheel) in a Ferris wheel story: say عجلة / عجلة الملاهي")
    if "ترام" in blob and "tram" not in blob.lower().replace("trampoline", ""):
        out.append("uses ترام but no tram is in the story")
    if len((ep.get("story_sentence_en") or "").split()) > 40:
        out.append("story_sentence_en over 40 words: it must be one plain sentence")
    if not (ep.get("surprise") or "").strip():
        out.append("missing surprise")
    if not (ep.get("surprise_en") or "").strip():
        out.append("missing surprise_en (the English description the image is drawn from)")
    if "انتظروا" in json.dumps(ep, ensure_ascii=False):
        out.append("contains انتظروا (continuation hook)")
    if ep.get("cliffhanger"):
        out.append("cliffhanger is not empty")
    if "للأطفال" in json.dumps(ep, ensure_ascii=False):
        out.append("contains للأطفال: never frame the episode as for children")
    # main 2026-12-20: the 15Z Short went out as "بسبوسة: ... | Basbusa" because the pair did not
    # fit and the builder kept the colon clause, which is only her name. The pair has to fit whole
    # inside YouTube's 100 characters, so a title that eats the room is asked again - softly, so a
    # long title can never cost the slot.
    # main 2026-12-21, from Sherif's review of 803PEr-xRlI: the Short was five scenes that read as
    # two pictures in 18 seconds. The cut count is the assembler's business, but a set of scenes
    # that all frame the same thing cannot look like more than one picture however often it is cut,
    # so the script is asked for framing variety and for scenes that are actually different.
    if not mode.is_long():
        out.extend(variety_problems(scenes))
    for i, sc in enumerate(scenes, 1):
        cap = (sc.get("caption") or "").strip()
        if mode.is_speaking():
            nar = (sc.get("narration") or "").strip()
            if not nar:
                out.append(f"scene {i} missing narration (long episodes have a voiceover)")
            elif len(nar.split()) > (10 if mode.is_long() else 6):
                out.append(f"scene {i} narration too long")
            if (sc.get("speaker") or "") not in ("Basbusa", "Ghorab"):
                out.append(f"scene {i} speaker must be Basbusa or Ghorab")
            elif "يا بسبوسة" in nar and sc.get("speaker") == "Basbusa":
                out.append(f"scene {i} speaker attribution: a line addressing Basbusa is Ghorab's (soft)")
            elif "يا غراب" in nar and sc.get("speaker") == "Ghorab":
                out.append(f"scene {i} speaker attribution: a line addressing Ghorab is Basbusa's (soft)")
            cap = nar or cap
        if not cap:
            out.append(f"scene {i} missing caption")
        elif len(cap.split()) > 10:
            out.append(f"scene {i} caption too long")
        if not (sc.get("caption_en") or "").strip():
            out.append(f"scene {i} missing caption_en")
        elif len(sc["caption_en"].split()) > 8:
            out.append(f"scene {i} caption_en over 8 words")
        if not sc.get("image_prompt"):
            out.append(f"scene {i} missing image_prompt")
        if sc.get("narration") and not mode.is_speaking():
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
    # main 2026-12-22: the long slot's word count decides its voice length; check it here.
    out.extend(long_length_problems(ep))
    out.extend(title_shape_problems(ep, pn))
    # main 2026-12-22: a caption that is not a readable line is a defect, not a style choice.
    out.extend(caption_problems(ep))
    if not out:
        out.extend(caption_review(ep))
    # main 2026-12-21: one world per day, across both slots.
    out.extend(same_day_world(ep))
    return out


TITLE_LIMIT = 100
# English verbs a title can open with, so the name goes in front of a sentence that already reads
# as one ("Basbusa saves the ..."), not in front of a fragment.
_EN_VERB_FIRST = (
    "saves", "save", "reveals", "reveal", "rescues", "rescue", "protects", "protect", "finds",
    "find", "follows", "follow", "chases", "chase", "escapes", "escape", "stops", "stop",
    "helps", "help", "guards", "guard", "uncovers", "uncover", "discovers", "discover",
    "traps", "trap", "catches", "catch", "returns", "return", "solves", "solve",
)


def _title_ok(before: str, after: str, name: str) -> bool:
    """Whether a repaired title keeps the story, names her once, reads and fits."""
    if before.lower() not in after.lower():          # every word of the model's title survives
        return False
    if after.lower().count(name.lower()) != 1:       # never a repeated name
        return False
    if after.startswith(name + " و"):                # the shape the prompt already forbids
        return False
    if len(after) > TITLE_LIMIT:
        return False
    return True


def repair_title(title: str, title_en: str):
    """(title, title_en, notes): name Basbusa when the model's title left her out.

    main 2026-12-19: "title must name بسبوسة" is one of the two hard script rules, and it cost
    the 18Z slot after three attempts - every other problem in the last attempt was soft. A
    missing name is a wording defect, not a story defect, and it is repairable without another
    model call: her name goes in front of the sentence the model wrote, in the form that reads
    naturally (in front of an Egyptian present-tense verb, a label with a colon otherwise), and
    nothing else about the title changes. The repair is refused - so the rule still speaks - when
    it would repeat the name, read as a fragment, break the 100-character limit, or drop any word
    the model wrote. The place name and the part marker are carried over untouched."""
    notes = []
    title, title_en = title or "", title_en or ""
    out_ar, out_en = title, title_en
    if title and "بسبوسة" not in title:
        first = title.split()[0] if title.split() else ""
        cand = (f"بسبوسة {title}" if first.startswith(("بت", "هت"))
                else f"بسبوسة: {title}")
        if _title_ok(title, cand, "بسبوسة"):
            out_ar = cand
            notes.append(f"title repaired: {cand}")
        else:
            notes.append(f"title repair refused, leaving it to the rule: {title}")
    if title_en and "basbusa" not in title_en.lower():
        m = re.match(r"[^A-Za-z]*([A-Za-z][A-Za-z']*)", title_en)
        verb = m.group(1).lower() if m else ""
        if verb in _EN_VERB_FIRST:
            cand = title_en[:m.start(1)] + "Basbusa " + verb + title_en[m.end(1):]
        else:
            cand = f"Basbusa: {title_en}"
        if _title_ok(title_en, cand, "Basbusa"):
            out_en = cand
            notes.append(f"title_en repaired: {cand}")
        else:
            notes.append(f"title_en repair refused, leaving it to the rule: {title_en}")
    return out_ar, out_en, notes


SILENT_BRIEF = (
    "SILENT EPISODE - READ THIS FIRST. Nothing is spoken and nothing is voiced. Every scene has "
    "NO \"narration\" field and no voiceover, dialogue or spoken line of any kind: do not write "
    "one, not even an empty one. A scene carries exactly: caption (Arabic, the on-screen beat), "
    "caption_en (the same beat in English), image_prompt, shot, rival, hold. The story is told by "
    "the pictures and those two captions alone.\n\n"
)


def silent_prefix(speaking: bool) -> str:
    """What goes in front of the script brief (main 2026-12-21)."""
    return "" if speaking else SILENT_BRIEF


def strip_silent_narration(ep: dict) -> int:
    """Remove any narration a silent-slot script still wrote; return how many scenes it touched.

    main 2026-12-21: the 15Z build died three attempts in a row on "scene N has narration (silent
    format has no voice)". The brief already said "no voiceover, no spoken narration", but it sat
    late in a long prompt while the JSON schema still showed a narration field, and the model
    filled it. A silent episode has no use for that field anywhere downstream, so a script that
    carries one is made silent rather than losing the slot - and the caption rules still have to
    pass, so a story that lived only in the narration still fails on its captions."""
    n = 0
    for sc in ep.get("scenes") or []:
        if isinstance(sc, dict) and sc.pop("narration", None) is not None:
            n += 1
    return n


def variety_problems(scenes: list, min_shots: int = 4, overlap: float = 0.72) -> list:
    """Why a Short's scenes would read as one picture (main 2026-12-21).

    From Sherif's review of 803PEr-xRlI: five scenes, 18 seconds, and the whole thing looked like
    two pictures. However often the assembler cuts, a set that frames the same thing and describes
    the same picture cannot look like more than one image, so the script is asked for framing
    variety and for scenes that are actually different. Soft: this asks again, it never costs a
    slot."""
    out = []
    shots = [(sc.get("shot") or "").strip().lower() for sc in scenes]
    if len({x for x in shots if x}) < min_shots:
        out.append(f"a 5-scene Short needs at least {min_shots} different shots, this has "
                   f"{sorted({x for x in shots if x})}: the same framing repeated reads as one "
                   f"still picture (soft)")
    prompts = [" ".join((sc.get("image_prompt") or "").lower().split()) for sc in scenes]
    for a in range(len(prompts)):
        for b in range(a + 1, len(prompts)):
            wa, wb = set(prompts[a].split()), set(prompts[b].split())
            if len(wa) >= 8 and len(wb) >= 8:
                j = len(wa & wb) / max(1, len(wa | wb))
                if j > overlap:
                    out.append(f"scenes {a + 1} and {b + 1} describe nearly the same picture "
                               f"({j:.0%} the same words): change the framing or the place so the "
                               f"episode does not read as one image (soft)")
                    break
    return out


def repair_titles(ep: dict) -> dict:
    """Apply repair_title to an attempt before the rules see it, printing what it did."""
    t, te, notes = repair_title(ep.get("title") or "", ep.get("title_en") or "")
    ep["title"], ep["title_en"] = t, te
    for n in notes:
        print(n, flush=True)
    return ep


def one_pass(user):
    if not API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set")
    body = json.dumps({
        "system_instruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"response_mime_type": "application/json"},
    }).encode()
    last = None
    # main 2026-12-11: a provider 503 cost the 18Z slot (every model returned 503 or timed out
    # inside four minutes and the build died). An outage must not cost a slot, so the model list
    # is walked three times with a growing pause before giving up - about five minutes in all.
    # main 2026-12-15: five minutes was still too short. Two builds died the same evening at
    # 15:07 and 15:52 on an outage that lasted most of an hour, while the build had two hours of
    # lead and used seven minutes of it. A fast pass still runs first; if every model is down,
    # _outage_wait keeps trying until the slot's deadline (pipeline/retry.py owns that clock).
    for rnd in range(3):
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
        if rnd < 2:
            print("script model unavailable, waiting 60s and retrying the whole list", flush=True)
            time.sleep(60)
    print(f"every model failed the fast pass ({last}); switching to the outage wait", flush=True)
    return _outage_wait(body)


def _one_round(body):
    """One walk over the model list; raises if every model is down. Used by the outage wait."""
    last = None
    for model in MODELS:
        try:
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={API_KEY}",
                data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                out = json.load(r)
            print("standalone script model (retry):", model, flush=True)
            return out["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last = e
            print(f"{model} failed: {e}", flush=True)
            time.sleep(10)
    raise RuntimeError(f"all Gemini script models failed: {last}")


def _outage_wait(body):
    """Keep asking until the slot's deadline instead of losing the build to a provider outage.

    pipeline/retry.py already owns this policy for the other Gemini steps: retry with spacing
    until a deadline that still leaves time to build and publish, then HOLD (a failed run, which
    does not count for the slot guard, so a later fire can take the slot). Reserve is 45 minutes
    because everything after the script - images, assembly, upload - has to fit inside it."""
    import retry
    return retry.call(lambda: _one_round(body), "script model (provider outage)",
                      reserve_s=int(os.environ.get("SCRIPT_RESERVE_S", 2700)),
                      cap_s=int(os.environ.get("SCRIPT_CAP_S", 5400)),
                      spacing_s=int(os.environ.get("SCRIPT_SPACING_S", 180)))


def extract_json(txt: str):
    s = txt.strip()
    s = s[s.find("{"): s.rfind("}") + 1]
    return json.loads(s)


def main() -> None:
    if mode.long_part() == 2 and (mode.last_long_row() or {}).get("mystery"):
        _m = mode.last_long_row()["mystery"]
        premise, data, path = {"id": _m.get("premise_id") or "part1", "continues": _m}, None, None
    else:
        ensure_premises()
        premise, data, path = pick_premise()
    setting = premise.get("setting") or ""
    if not setting and premise.get("continues"):
        setting = premise["continues"].get("title") or ""
        try:
            pool = json.loads((ROOT / "premises.json").read_text(encoding="utf-8")).get("premises", [])
            setting = next((p.get("setting") for p in pool if p.get("id") == premise["id"]), None) or setting
        except (OSError, ValueError):
            pass
    shp = title_shape()
    pn = mode.long_part()
    if mode.is_long():
        mode_note = ("LONG EPISODE: exactly 10 scenes (10 shots), about 43 seconds. The CHARACTERS SPEAK: every scene has a "
                     "\"speaker\" (Basbusa or Ghorab, both speak, Ghorab at least twice) and a \"narration\" field with the exact "
                     "line (8-9 Arabic words per line, 78-88 words in total) as a tense back-and-forth dialogue; that line is also "
                     "the on-screen caption. The best story of the day: 3 clues, a real twist.")
        if pn == 1:
            mode_note += (" THIS IS PART 1 OF A TWO-PART MYSTERY: it ends on a CLIFFHANGER (the last line or clue raises the "
                          "big question, open_end says exactly what Part 2 must answer). The title contains 'الجزء 1' (for "
                          "example '... | الجزء 1') and title_en contains 'Part 1'. The question card asks viewers who "
                          "they suspect, not about a next part.")
        elif pn == 2:
            lr = mode.last_long_row() or {}
            mode_note += (" THIS IS PART 2: continue the SAME mystery with the same setting, Basbusa and Ghorab, picking up "
                          "exactly at the open_end of Part 1, using its clues, and SOLVE it with a payoff and a warm ending. "
                          "The title contains 'الجزء 2' and title_en 'Part 2'. PART 1 (do not contradict it): "
                          + json.dumps(lr.get("mystery"), ensure_ascii=False))
    elif mode.is_speaking():
        mode_note = ("NORMAL EPISODE WITH A SHORT TWO-VOICE EXCHANGE: exactly 5 scenes, 15-22 seconds. Every scene has a "
                     "\"speaker\" (Basbusa or Ghorab, Ghorab at least once) and a \"narration\" field with the exact short "
                     "line spoken (at most 5 Arabic words, 20-28 words in total), a quick tense exchange; it is also the "
                     "on-screen caption.")
    else:
        mode_note = "NORMAL EPISODE: exactly 5 scenes, 15-22 seconds."
    user = ("Write one Basbusa Short now, from this premise only.\n"
            f"TITLE SHAPE for this episode: {shp[0]} - {shp[1]}. Do not open the title with \"بسبوسة و\".\n"
            f"Title: name the actual Egyptian place in Arabic. Keep the Arabic at most {ARABIC_TITLE_MAX} characters "
            f"and BOTH titles together at most {TITLE_PAIR_MAX} characters including the separator and any part markers. "
            "Keep a complete English phrase that names Basbusa; do not omit it.\n"
            "PREMISE: " + json.dumps(premise, ensure_ascii=False) + "\n"
            "RECENT EPISODES (do not reuse their setting, title shape, first-frame idea or "
            "kind of surprise): " + json.dumps(recent_episodes(), ensure_ascii=False) + "\n"
            "Remember: this is a MYSTERY (loss in line 1, 2-3 visible clues, a twist, an open last beat, Ghorab the crow as suspect or red herring, varied shots). First write the one-sentence story (want, obstacle, turn, ending), "
            "and make the pictures show all four. ONE visual surprise "
            "that is unmistakable in the first frame, short beat captions in Arabic with the "
            "English under them, the Egyptian place, exactly one orange cat, no continuation hook words. "
            + ("No part number. " if not pn else
               f"End title with ' | الجزء {pn}' and title_en with ' | Part {pn}'. ") + mode_note)
    user = silent_prefix(mode.is_speaking()) + user
    ep, errs, best = None, None, None
    for attempt in range(3):
        txt = one_pass(user if attempt == 0 else
                       user + f"\nYour previous answer broke these rules: {errs}. Fix them.")
        try:
            ep = extract_json(txt)
        except Exception as e:
            errs = f"unparseable JSON ({e})"
            print("attempt", attempt + 1, "unparseable:", e, flush=True)
            continue
        if not mode.is_speaking():
            _dropped = strip_silent_narration(ep)
            if _dropped:
                print(f"silent slot: dropped narration from {_dropped} scene(s)", flush=True)
        repair_titles(ep)
        ep["premise_id"] = premise["id"]
        ep["setting"] = setting
        errs = problems(ep)
        if not errs:
            break
        print("attempt", attempt + 1, "rule problems:", errs, flush=True)
        if all(is_soft(e) or is_reask(e) for e in errs):
            # main 2026-12-10: the attempt that names every clue beats the one with fewer problems.
            key = (bool(title_shape_problems(ep, pn)), _unnamed_clues(errs), len(errs))
            if best is None or key < best[2]:
                best = (ep, errs, key)
        ep = None
    if ep is None and best is not None:
        # Wording-only problems (word counts, a doubtful word) never cost a slot (Sherif
        # 2026-12-05: continuity beats strict review): publish the best attempt, the
        # checklist flags it for review after.
        ep, errs, _ = best
        print("publishing the best attempt with soft rule problems (flagged):", errs, flush=True)
    if ep is None:
        raise SystemExit(f"standalone script failed the rules after 3 attempts: {errs}")
    if title_shape_problems(ep, pn):
        # main 2026-12-24: the fallback carries an event from the story, not only the place name
        # ("بسبوسة في بورسعيد" said nothing happened). Stored on the episode so the upload path's
        # own fallback builds the same pair.
        from upload import fallback_title_pair, title_thing
        _th_ar, _th_en = title_thing(premise)
        ep["title_thing"], ep["title_thing_en"] = _th_ar, _th_en
        ep["title"], ep["title_en"] = fallback_title_pair(setting, pn, _th_ar, _th_en)
        ep["title_fallback"] = True
        print("TITLE FALLBACK:", ep["title"], "|", ep["title_en"], flush=True)
    _same = same_day_world(ep)
    try:
        (ROOT / "same_day_world.json").write_text(
            json.dumps({"problems": _same}, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    if _same:
        print("SAME-DAY WORLD FLAG (publishing anyway, review after): " + "; ".join(_same),
              flush=True)

    # The image model draws from English, so the surprise is attached to scene 1 verbatim.
    se = (ep.get("surprise_en") or "").strip()
    if se and ep.get("scenes"):
        ep["scenes"][0]["image_prompt"] = (
            (ep["scenes"][0].get("image_prompt") or "").strip()
            + " THE FRAME MUST CLEARLY SHOW, large and central and unmistakable in this "
              "first shot: " + se)
    ep["standalone"] = True
    ep["silent"] = True
    if mode.is_speaking():
        fix_speakers(ep)
        fix_clue_mapping(ep)
        ep["silent"] = False
        ep["narrated"] = True
        if mode.is_long():
            ep["mystery_slot"] = True
            if mode.long_part():
                ep["part_no"] = mode.long_part()
        for sc in ep["scenes"]:
            sc["caption"] = sc["narration"].strip()
        try:
            if int(ep.get("shock_scene") or 0) >= 2:
                ep["beat_scene"] = int(ep["shock_scene"])
        except Exception:
            pass
    # main 2026-12-10: two text-only passes over the final scene set, before any image or voice
    # is made - the insert framing variety, then the caption/frame match.
    vary_insert_framing(ep)
    fix_caption_frames(ep)
    # main 2026-12-23: a caption that names what its frame lacks is rewritten, and one that still
    # cannot be made to match is taken off the screen before any image or voice is spent.
    fix_caption_missing(ep)
    ep["part"] = 0
    ep["cliffhanger"] = ""
    ep["premise_id"] = premise["id"]
    ep.setdefault("story_type", "silent_twist")
    ep["opening_line"] = (ep["scenes"][0].get("caption") or "").strip()
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")

    # Premise spent: never hand it to a second episode.
    if path is not None:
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
    print("story sentence:", ep.get("story_sentence_en"))


def rework() -> None:
    """One rewrite after the story check failed (Sherif 2026-12-04): same premise, same
    slot, the scenes rewritten so a stranger sees the want and the problem. Rewrites
    episode.json only; the caller regenerates the images."""
    ep = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    rep = {}
    try:
        rep = json.loads((ROOT / "story_check_report.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    kind = "two-voice mystery Short (Basbusa and Ghorab speak every line)" if ep.get("narrated") else "silent Basbusa Short"
    user = (f"This {kind} FAILED the story check: a viewer could not follow it from "
            "the pictures and captions alone.\nWHAT THE VIEWER SAW: " + json.dumps(rep, ensure_ascii=False) +
            "\nTHE EPISODE: " + json.dumps(ep, ensure_ascii=False) +
            "\nRewrite it, same premise and same place. Make ONE plain sentence (want, obstacle, turn, ending) and rebuild every scene so the want is visible, the obstacle is visible in "
            "the picture, the turn is visible, and the last scene shows how it turned out. Keep the format rules. "
            "Every line that names a clue must have a frame that CONTAINS that clue object as the subject of the "
            "picture (shot \"detail\"), never a reaction face: that is what failed the check. "
            "The approved title pair is kept unchanged. Rewrite only the story. ")
    errs, new = None, None
    for attempt in range(3):
        txt = one_pass(user if attempt == 0 else user + f"\nYour previous answer broke: {errs}. Fix it.")
        try:
            new = extract_json(txt)
        except Exception as e:
            errs = f"unparseable JSON ({e})"
            new = None
            continue
        if "للأطفال" in json.dumps(new, ensure_ascii=False):
            errs, new = ["contains للأطفال: never frame the episode as for children"], None
            continue
        for k in ("title", "title_en", "setting", "title_fallback", "title_thing",
                  "title_thing_en"):
            new[k] = ep.get(k)
        errs = problems(new)
        if ep.get("title_fallback"):
            title_errors = title_shape_problems(new, mode.long_part())
            errs = [e for e in errs if e not in title_errors
                    and not e.startswith("title opens with the same word")]
        if not errs:
            break
        new = None
    if new is None:
        raise SystemExit(f"story rework failed the rules: {errs}")
    se = (new.get("surprise_en") or "").strip()
    if se and new.get("scenes"):
        new["scenes"][0]["image_prompt"] = ((new["scenes"][0].get("image_prompt") or "").strip()
            + " THE FRAME MUST CLEARLY SHOW, large and central and unmistakable in this first shot: " + se)
    for k in ("standalone", "silent", "part", "cliffhanger", "premise_id", "narrated",
              "mystery_slot", "part_no"):
        new[k] = ep.get(k, new.get(k))
    if new.get("narrated"):  # a reworked dialogue episode keeps its voiceover, its part and its captions
        for sc in new.get("scenes") or []:
            if (sc.get("narration") or "").strip():
                sc["caption"] = sc["narration"].strip()
        try:
            if int(new.get("shock_scene") or 0) >= 2:
                new["beat_scene"] = int(new["shock_scene"])
        except Exception:
            pass
        fix_speakers(new)
        fix_clue_mapping(new)
        vary_insert_framing(new)
        fix_caption_frames(new)
        fix_caption_missing(new)
    new.setdefault("story_type", ep.get("story_type", "silent_twist"))
    new["opening_line"] = (new["scenes"][0].get("caption") or "").strip()
    new["reworked"] = True
    (ROOT / "episode.json").write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
    print("story rework written:", new.get("title"), "|", new.get("story_sentence_en"))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rework":
        rework()
    else:
        main()
