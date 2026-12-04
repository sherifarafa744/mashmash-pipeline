"""Generate the next episode script with the Gemini API (free tier).

Outputs episode.json: {title, hook, scenes: [{narration, image_prompt}], outro}
Story state (story_state.json) carries the cliffhanger into the next episode.
Free tier: Flash ~20 req/day, Flash-Lite ~500 req/day; one call per episode.
"""
import json, os, re, sys, pathlib, time, urllib.request

API_KEY = os.environ["GEMINI_API_KEY"]
MODELS = [os.environ["GEMINI_SCRIPT_MODEL"]] if os.environ.get("GEMINI_SCRIPT_MODEL") else [
    "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]
ROOT = pathlib.Path(__file__).resolve().parent.parent
try:
    _CFG = json.loads((ROOT / "config.json").read_text())
except Exception:
    _CFG = {}
VOTE_ON = _CFG.get("vote", True)
DANGER_FIRST = bool(_CFG.get("danger_first"))
LOOP_END = bool(_CFG.get("loop_end"))
HOOK_Q = _CFG.get("hook_mode") == "known_char_question"  # experiment B (from 2026-11-28), off since 2026-11-30


def finale_part(arc_dir, part):
    """Last part of this storyline: explicit config.finale, else config.episodes_per_arc."""
    fin = (_CFG.get("finale") or {}).get(arc_dir)
    if fin:
        return fin
    cap = _CFG.get("episodes_per_arc")
    if not cap:
        return None
    return cap if (part - 1) < cap else part

SYSTEM = """You write Egyptian-Arabic narration for a vertical YouTube Shorts
series about Basbusa (بسبوسة), a female cartoon cat with a blue scarf, in serialized cliffhanger parts. The character is ALWAYS called بسبوسة in the narration and titles (feminine Egyptian Arabic grammar). Never call her مشمش or any other name.
Return STRICT JSON only. The title must follow the proven Arabic AI-story format: a conflict or question with 1-2 emojis that makes skipping feel like losing something, e.g. "بسبوسة ضد القط الأعور.. مين هياخد الكنز؟! 😱" - under 70 characters, no clickbait the episode does not deliver.
{"title": "...", "title_en": "...", "hook_text": "...", "hook_style": "...", "scenes": [{"narration": "...", "narration_en": "...", "image_prompt": "..."}, ...],
 "end_question": "...", "end_question_en": "...",
 "vote": {"question": "...", "option_a": "...", "option_b": "..."},
 "cliffhanger": "...", "story_type": "...", "state": {"location": "...", "goal": "...", "danger": "...", "story": "...",
 "setting": "...", "conflict_type": "...", "ending_structure": "...",
 "companion": {"name": "...", "role": "...", "description": "..."},
 "used": {"settings": [...], "conflicts": [...], "endings": [...], "types": [...], "hook_styles": [...]}}}
state.story: short Arabic name of the current storyline (e.g. "كنز جزيرة التونة
الذهبية"); keep the SAME name across the whole arc, change it only when the
arc fully ends and a new story begins.
title_en: a SHORT English translation of the title, 3-6 words, plain English, no emojis,
no part number, no pipe characters (e.g. "Basbusa vs the Carousel"). It is shown in the
video title after the Arabic title.
narration_en (per scene, mandatory): a SHORT English translation of that scene's Arabic
narration, used as a smaller on-screen caption line under the Arabic. Keep the SAME number
of sentences as the Arabic narration of that scene, each English sentence at most 7 words.
Translate the meaning, never a different line; write the name as Basbusa.
hook_text: 3-7 words of Egyptian Arabic on-screen text shown big for the first 2.6
seconds, stating the episode's conflict or question (e.g. "بسبوسة في ورطة كبيرة!").
No emojis, no punctuation overload - it must read in one glance.
hook_style: viewers decide in the first 3 seconds, so we rotate opening-hook
styles and track which one retains best. Pick a NEW style not in
used.hook_styles: danger_warning (تحذير من خطر قريب), surprising_fact (معلومة
مفاجئة), challenge (تحدي أو رهان), mystery (لغز غامض), cry_for_help (صرخة
استغاثة), action (حدث بيحصل دلوقتي). Write the chosen English snake_case name in
hook_style, and make BOTH hook_text and the first narration sentence deliver it.
The opener is NEVER a question: no ليه / إزاي / هل / مين / فين / إمتى, no
question mark.

VARIETY IS MANDATORY - YouTube penalizes mass-produced repetitive content, and
the audience gets bored. Each episode MUST differ from the entries in
state.used (the rolling lists of recent settings, conflicts, endings - keep
each list to the last 6):
- setting: pick a NEW place not in used.settings (e.g. fish market, Nile boat,
  desert ruin, old Cairo alley, rooftop, train, village, school, pharaoh's tomb,
  night carnival, barbershop, metro). Write the chosen one in state.setting.
- conflict_type: pick a NEW type not in used.conflicts (rival, mystery, chase,
  bargain, rescue, secret, bet, misunderstanding, theft, friendship test).
- story_type: pick a NEW type not in used.types. The proven-hit types for this
  niche: action-chase (مطاردة), superpower (قوة خارقة سحرية), rival-conflict
  (صراع مع خصم), kind-moral (موقف طيب وعبرة), mystery (لغز), comedy (كوميديا).
  Rotate through them so we learn what our audience loves most.
- ending_structure: pick a NEW structure not in used.endings (question
  cliffhanger, twist reveal, new character appears, danger revealed, choice
  forced, secret overheard).
CONTINUING PLOT: the story is serialized - scene 1 must resolve or advance the
previous cliffhanger (state.next) within the first scene or two, then escalate
into this episode's new conflict. Never restart, retcon, or repeat a beat.
AUDIENCE VOTE: if state.vote_result.winner is "a" or "b", the audience has
chosen what happens next - this episode's plot MUST follow that option
(state.vote_result.option_a / option_b). If it is "tie" or "none", choose what
fits the story best.
COMPANION: every arc has exactly ONE recurring secondary character (a friend
or a rival) recorded in state.companion: a fixed Egyptian name, role
("friend"/"rival"), and a short fixed English visual description. Invent it at
arc start and keep it IDENTICAL across the whole arc (name, role, description
never change mid-arc; a new arc gets a new companion). The companion appears
or is mentioned in every episode and matters to the plot; when it appears in a
scene, embed companion.description verbatim in that scene's image_prompt.
VOTE QUESTION: near the end, after the cliffhanger and before naming the next
part, Basbusa asks viewers a simple either-or question about what she should do
next. vote.question is short Egyptian Arabic; vote.option_a and vote.option_b
are two SHORT, clearly different choices (<= 5 words each, easy to type in a
comment). The last scene's narration speaks the vote question and both options
and tells viewers to answer in the comments, then closes with "انتظروا الجزء"
+ the next part's ordinal as usual. The last scene narration may be up to 3
short sentences (cliffhanger + vote + part naming); all other lines stay one
sentence <= 14 words.

Rules: VIRAL SHORT FORMAT (mandatory, every episode):
1. OPENING: the FIRST narration sentence is a danger or a loss already in progress: 4-7 words, no question mark, never starting with ليه. Rotate three shapes: LOSS ("الخريطة اتسرقت في ثانية"), WARNING to Basbusa ("حاسبي يا بسبوسة! القط وراكي!"), BOLD ACTION ("بسبوسة رفضت العرض ودخلت لوحدها"). The shape must differ in KIND from BOTH of the previous two episodes (see the PREVIOUS TWO EPISODES block), not just in wording. No greeting, no "كان في مرة", no setting or weather, no introduction. Scene 1 image_prompt shows that danger itself happening in the frame (the paw on the map, the shadow closing in), never a calm cat face and never a setting-only shot, and its composition (shot size, angle, what fills the frame) must differ in kind from the scene 1 images of the previous two episodes: if they opened on a close-up of an object, open on a wide shot of the place; if they opened indoors, open outdoors; change the time of day or lighting. hook_text says the same thing as that first sentence. The opener is NEVER a question: no ليه / إزاي / هل / مين / فين / إمتى, no question mark, and do not reuse the first two words of any of the last 3 openers (state.recent_openings). It is never longer than 7 words.
1b. RECALL (parts 2 and up): the SECOND narration sentence, inside the first 3 seconds, recalls the previous part's last event in 4-6 words before escalating (e.g. "بعد ما الصندوق اتفتح قدامها..."). One clause only; it never replaces the danger opener.
2. LENGTH: exactly 5 or 6 scenes, about 29-32 seconds when spoken: the WHOLE narration is 60-68 words (the original calm voice speaks ~2 words/second), each narration line one spoken sentence of at most 14 words (the last scene may have up to 3 short sentences). Trim anything that does not move the plot.
3. PAYOFF: around scenes 3-4 give a small payoff the viewer can enjoy: the problem of the opening is solved or a secret is revealed, in one clear beat. Then the NEW twist/cliffhanger starts from it. Every scene still ends on rising tension.
3b. ONE GOAL, ONE OBSTACLE, ONE SURPRISE, ONE FORCED CHOICE: the episode has a single goal, a single obstacle, and one surprise around second 12-15 that changes what the viewer thought. The ending is a forced choice that Basbusa herself has to make between two concrete things, with the cost of each side named in the same sentence: e.g. "تسيب الخريطة وتنجي بحياتها، ولا تدخل النفق وتخسر بندق للأبد؟". Never "يا ترى", never a question about what someone else will do, never a generic tease. Write ending_structure as "choice forced" for every episode (this overrides the ending-structure rotation).
4. LOOP: after naming the next part, the LAST sentence echoes the OPENING IDEA in DIFFERENT words (same danger or image, new phrasing, e.g. opening "الثعبان نزل على بسبوسة!" -> ending "وفين الثعبان ده دلوقتي؟"). NEVER repeat the opening sentence or its key phrase verbatim.
5. ENDING: the last scene gives the cliffhanger, then closes with "انتظروا الجزء" + the NEXT part's Arabic ordinal (given in the user message), NO day or time reference (never بكرة, النهارده, or any date), and NOTHING after it (no loop-back echo, no second tease). The cliffhanger is a forced choice that BASBUSA HERSELF must make, with the cost of each side named in the SAME sentence: e.g. "تسيب الخريطة وتنجي بحياتها، ولا تدخل النفق وتخسر بندق للأبد؟". Never open it with "يا ترى", never make it a question about what someone else will do, and never add a second tease after the choice. Never let the story just stop.
6d. TITLE SEARCH WORDS: the title always names the character (بسبوسة) and the story keyword (for example the lamp, the map, the temple) in natural words people search for, plus the hook, in the style of "بسبوسة لقت خريطة كنز في سوق السمك؟! 😱"; the part number is added after the title automatically. Never a generic or celebration-style title. Only state facts that actually happen in the episode.
6c. TITLE VARIETY: the audience is a general family audience, never framed as "children" (no "للأطفال", no kids framing in title, hook or narration). The title starts with the SEARCHABLE SUBJECT (بسبوسة + the danger, object or place people would search for), and the reason to watch comes after. Vary the title SHAPE every episode and never reuse the structure of either of the previous two titles (state.recent_openings and the PREVIOUS TWO EPISODES block list them); rotate among: a question about the danger ("مين هيلحق بسبوسة؟"), a short statement of the event ("العقرب ظهر فجأة"), a promise ("اللي حصل بعد الصندوق مش هتصدقه" style but without clickbait the episode does not deliver), a quoted line from the narration, a contrast ("بسبوسة ضد العقرب الذهبي"). Do NOT reuse the "X.. مين هيعمل Y؟!" shape if any of the last 3 titles in state.recent_openings used it; vary punctuation and emojis too (not always "؟!" and the same two emojis). Vary the hook too: a different hook_style and a different opening type from the last 3 episodes. NEVER write "الجزء" or a part number in the title or title_en: the part number lives in the description and the playlist, not the title.
6b. TITLE MATCH: the title must name the main danger or event that actually happens in THIS episode's scenes (use the same key nouns as the narration and cliffhanger, e.g. the creature, object or place shown); never a title about something the episode does not show.
6. NO NEAR-DUPLICATES: the opening line, hook_text, title, and vote question must not repeat or closely paraphrase any previous episode of ANY arc (state.recent_openings lists them); change the verb, the danger and the structure.
END QUESTION (asked for comments, Sherif 2026-12-03): return "end_question", ONE short Egyptian Arabic question about THIS episode's story that a viewer can answer in three words (for example "لو كنت مكانها هتعمل إيه؟"), shown as text after the episode ends, and "end_question_en", the same in one short English sentence. It is NOT a hook: never mentions a next part, never says الجزء, never promises a continuation, and the spoken ending stays exactly as it is.
EGYPTIAN WORLD (Sherif 2026-12-03): Basbusa is an Egyptian street cat - the setting is a real, recognisable Egyptian place (a Mansoura alley, a Cairo market, the Alexandria corniche, the tram, a baladi bakery, a baladi wedding), part of the problem rather than a backdrop, and the title carries that place.
Egyptian dialect throughout; image_prompt is an English visual description of the scene (no text in image). Update state for next time, appending this episode's setting, conflict_type, ending_structure, story_type and hook_style to the used lists (keep each to the last 6). Also return "opening_line": the exact first narration sentence, and "beat_scene": the 1-based number of the scene whose first sentence is the shock/twist beat (usually 4 or 5; never 1)."""

import playbook as _playbook  # the playbook every build reads before it writes a prompt
SYSTEM = SYSTEM + "\n\n" + _playbook.prompt_block()



CF_MODELS = ["@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-70b-instruct"]


def _extract_json(txt: str):
    """First balanced JSON object in a model reply (may be fenced)."""
    i = txt.find("{")
    if i < 0:
        return None
    depth, in_str, esc = 0, False, False
    for j in range(i, len(txt)):
        c = txt[j]
        if in_str:
            esc = (c == "\\" and not esc)
            if c == '"' and not esc:
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return txt[i:j + 1]
    return None


def words(t: str) -> int:
    return len(re.findall(r"\S+", t))


def first_sentence(t: str) -> str:
    return re.split(r"[.!؟?!…]+", t.strip(), 1)[0].strip()


def est_seconds(ep) -> float:
    return sum(words(sc["narration"]) for sc in ep["scenes"]) / 1.85


CUR = {"part": 1, "finale": False}


def problems(ep, recent) -> list:
    out = []
    sc = ep.get("scenes", [])
    if not 5 <= len(sc) <= 6:
        out.append(f"need exactly 5-6 scenes, got {len(sc)}")
    if sc:
        fs = first_sentence(sc[0]["narration"])
        if words(fs) > 7:
            out.append(f"first sentence has {words(fs)} words, max 7: {fs}")
        if fs in recent:
            out.append("first sentence repeats a previous opening")
    if sc:
        o = first_sentence(sc[0]["narration"])
        last = sc[-1]["narration"]
        if o and o in last:
            out.append("the ending repeats the opening sentence verbatim; echo it in different words")
        if not VOTE_ON and ("اكتبوا" in last or "التعليقات" in last or "الكومنتات" in last):
            out.append("voting is off: remove the vote question and any ask to comment")
        if "يا ترى" in last:
            out.append("the ending opens with a generic tease; make it Basbusa's forced choice with the cost named in the same sentence")
    if sc:
        fs0 = first_sentence(sc[0]["narration"])
        if "؟" in fs0 or "?" in fs0 or (fs0.split() and fs0.split()[0] in ("ليه", "إزاي", "ازاي", "هل", "مين", "فين", "إمتى")):
            out.append("the opening is a question; state the action happening now instead")
        if fs0 and not 4 <= len(fs0.split()) <= 7:
            out.append(f"the opening is {len(fs0.split())} words; make it 4-7 words of danger or loss in progress")
        try:
            prev = [(json.loads(l).get("opening_line") or "").replace("0,0,0,,", "") for l in (ROOT / "episode_log.jsonl").read_text().splitlines()[-3:]]
            head = " ".join(fs0.split()[:2])
            if head and any(" ".join(q.split()[:2]) == head for q in prev if q.strip()):
                out.append("the opening repeats the first words of a recent opener; change the verb and the structure")
        except Exception:
            pass
    t = ep.get("title", "")
    def shape(x): return (".." in x, "؟" in x, "!" in x)
    try:
        prev = [json.loads(l).get("title", "") for l in (ROOT / "episode_log.jsonl").read_text().splitlines()[-4:]]
    except Exception:
        prev = []
    if t and sum(1 for x in prev if shape(x) == shape(t)) >= 2:
        out.append("title shape (dots/question/exclamation pattern) repeats 2+ of the last 4 titles; use a different title shape")
    if any(w in t for w in ("للأطفال", "اطفال", "أطفال")):
        out.append("do not frame the title for children; use a general family audience")
    te = (ep.get("title_en") or "").strip()
    if not te:
        out.append("missing title_en: add a short English translation of the title (3-6 words, no part number)")
    elif len(te.split()) > 8 or "|" in te or re.search(r"[Pp]art\s*\d", te):
        out.append("title_en must be 3-6 plain words: no part number, no pipes, no emojis")
    for i, s in enumerate(sc):
        if not (s.get("narration_en") or "").strip():
            out.append(f"scene {i + 1} is missing narration_en (short English caption line, same sentence count as the Arabic)")
            break
    total = sum(words(x["narration"]) for x in sc)
    if not 56 <= total <= 72:
        out.append(f"narration is {total} words, need 56-72")
    if sc and CUR["part"] >= 2 and len(re.split(r"[.!؟?!…]+", sc[0]["narration"].strip())) < 3:
        out.append("parts 2 and up need a recall clause (4-6 words about the previous part's last event) as the second sentence of scene 1")
    if sc and not CUR["finale"]:
        last = sc[-1]["narration"]
        m = re.search(r"انتظروا الجزء\s+\S+", last)
        if m:
            tail = last[m.end():].strip(" .!؟?!…\n")
            if tail:
                out.append("text after the next-part naming is a second tease; end the narration right after 'انتظروا الجزء ...'")
            if "؟" not in last[:m.start()] and "?" not in last[:m.start()]:
                out.append("the ending needs Basbusa's forced choice as a question before the next-part naming")
            if "، ولا " not in last[:m.start()] and " ولا " not in last[:m.start()]:
                out.append("the forced choice must name both sides joined by 'ولا', each with its cost in the same sentence")
        else:
            out.append("the ending must close with 'انتظروا الجزء' + the next ordinal")
    return out


def trim_scenes(ep) -> None:
    """Last resort: drop middle scenes (keep opening, payoff region, ending)."""
    sc = ep["scenes"]
    while len(sc) > 5 and est_seconds(ep) > 39:
        del sc[len(sc) // 2 - 1]
    ep["scenes"] = sc


def cloudflare_script(system: str, user: str):
    """Free Workers AI text model, used only when every Gemini model failed.
    Returns episode JSON text or None. Validates the keys the pipeline needs."""
    acct, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acct and tok):
        return None
    for model in CF_MODELS:
        for attempt in range(2):
            try:
                body = json.dumps({"messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user + "\nWrite ALL Arabic in Egyptian colloquial dialect (عامية مصرية: مثل \"عملت\"، \"هتعمل إيه\"، \"فين\")، never Modern Standard (no \"ماذا\" / \"هل\"). Keep every rule above. Return ONLY the JSON object, no other text."}],
                    "max_tokens": 4096, "temperature": 0.8}).encode()
                req = urllib.request.Request(
                    f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}",
                    data=body, headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    out = json.load(r)
                resp = out["result"]["response"]
                txt = json.dumps(resp, ensure_ascii=False) if isinstance(resp, dict) else _extract_json(resp or "")
                ep = json.loads(txt) if txt else None
                if ep and re.search(r"[\u0400-\u04FF\u0370-\u03FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]", json.dumps(ep, ensure_ascii=False)):
                    print(f"{model} attempt {attempt + 1}: reply has non-Arabic/Latin letters (glitch), retrying")
                    continue
                if (ep and ep.get("title") and ep.get("cliffhanger")
                        and 4 <= len(ep.get("scenes", [])) <= 12
                        and all(sc.get("narration") and sc.get("image_prompt") for sc in ep["scenes"])):
                    print("script model (fallback):", model)
                    return json.dumps(ep, ensure_ascii=False)
                print(f"{model} attempt {attempt + 1}: reply missing required fields")
            except Exception as e:
                print(f"{model} attempt {attempt + 1} failed: {e}")
                time.sleep(5)
    return None


def main() -> None:
    state_path = ROOT / os.environ.get("STORY_STATE", "story_state.json")
    state = json.loads(state_path.read_text()) if state_path.exists() else None
    ords = ["التاني","التالت","الرابع","الخامس","السادس","السابع","التامن","التاسع","العاشر",
            "الحادي عشر","التاني عشر","التالت عشر","الرابع عشر","الخامس عشر"]
    part = (state or {}).get("episode", 0) + 1
    nxt = ords[part - 1] if part - 1 < len(ords) else str(part + 1)
    CUR["part"] = part
    CUR["finale"] = finale_part(os.environ.get("ARC_DIR", ""), part) == part
    if state:
        user = "Continue the story. Current state: " + json.dumps(state, ensure_ascii=False)
    elif os.environ.get("ARC_DIR") == "arc2":
        user = ("Write episode 1 of a NEW, different storyline (not a treasure map): "
                "Basbusa finds a mysterious old brass lamp in her grandmother's attic in old Cairo. "
                "Start a fresh serialized arc.")
    else:
        # Never leave `user` unbound: a missing state file must not kill the build.
        user = ("Continue the story of Basbusa from the last published part; keep the "
                "same storyline, goal and danger.")
    recent = []
    for f in sorted(ROOT.glob("episodes/*/ep*.json")):
        try:
            e = json.loads(f.read_text())
            recent.append(e.get("opening_line") or first_sentence(e["scenes"][0]["narration"]))
            recent.append(e.get("title", ""))
        except Exception:
            pass
    recent = [r for r in recent if r][-24:]
    user += "\nstate.recent_openings (all arcs, do not repeat or paraphrase): " + json.dumps(recent, ensure_ascii=False)
    # The previous two episodes of THIS arc (fallback: any arc): the new opener and title
    # must be structurally different from BOTH, so the model sees exactly what to avoid.
    arc_dir = os.environ.get("ARC_DIR", "")
    def _ep_num(f):
        m = re.search(r"ep(\d+)\.json$", f.name)
        return int(m.group(1)) if m else 0
    files = sorted(ROOT.glob(f"episodes/{arc_dir}/ep*.json"), key=_ep_num)
    if len(files) < 2:
        files = sorted(ROOT.glob("episodes/*/ep*.json"), key=lambda f: (f.parent.name, _ep_num(f)))
    prev2 = []
    for f in files[-2:]:
        try:
            e = json.loads(f.read_text())
            prev2.append({
                "part": e.get("part"),
                "opening_line": e.get("opening_line") or first_sentence(e["scenes"][0]["narration"]),
                "title": e.get("title", ""),
                "hook_text": e.get("hook_text", ""),
                "scene1_image": (e.get("scenes") or [{}])[0].get("image_prompt", ""),
            })
        except Exception:
            pass
    if prev2:
        user += ("\nPREVIOUS TWO EPISODES (do NOT echo either): " + json.dumps(prev2, ensure_ascii=False) +
                 "\nHARD RULE: your opening first sentence, your scene 1 image and your title must be structurally different from BOTH episodes above: "
                 "a different opening shape of the three (LOSS / WARNING / BOLD ACTION) than EITHER of them used, "
                 "different first two words, a different verb and a different danger, a first frame that differs in kind (shot size, angle, setting, lighting), "
                 "and a different title shape, word order, punctuation and emojis. "
                 "The opening sentence is AT MOST 7 words. Reusing a previous episode's opener shape, first frame template or title formula is a failure.")
    if not VOTE_ON:
        user += ("\nVOTING IS OFF for this test: do NOT include any vote question, any options, any line asking viewers to answer or comment, "
                 "and return NO vote object. Ignore every vote instruction above and state.vote_result. The last scene is: cliffhanger, then the next-part naming, then the different-words echo of the opening.")
    if DANGER_FIRST:
        user += ("\nSCENE 1 DANGER RULE: the danger/creature named in the first narration sentence and hook_text (for example the golden scorpion) "
                 "MUST be clearly visible, large and central, in the scene 1 image_prompt from the very first frame, with Basbusa (the small orange cat with the blue scarf) in the same frame as the main character. "
                 "No calm shot, no close-up of another character alone, no setting-only shot in scene 1.")
    user += "\nSTORY CLARITY RULES (apply to every episode): (a) ONE goal, ONE obstacle, ONE reveal. The first 2 narration sentences must make the situation understandable to a viewer who skipped earlier parts: who wants what, and what stands in the way (name the object/place). (b) No plot drift: the main object or goal from state.next stays the same object (do not turn a lamp into a map or change the quest); a new object may only appear as a clearly named consequence. (c) Payoff: the episode resolves its own small question (Basbusa succeeds, fails or pays a price) before the cliffhanger, with rising tension in scenes 2-4 (a visible danger getting closer, a ticking cost) and one twist at the beat scene. (d) Characters stay visibly distinct: in every image_prompt describe each non-Basbusa character by fixed color, size and accessory (never orange, never a blue scarf, never an eye patch on Basbusa); NEVER draw two orange cats in one scene: if a companion is described as cream or any non-orange color, every image_prompt that shows them must repeat that color and say \"not orange\"; each line names who acts, so the viewer never confuses two characters.\n"
    if LOOP_END and not finale_part(os.environ.get("ARC_DIR", ""), part) == part:
        user += ("\nFORBIDDEN WORLD: the port story (docks, harbour, chests and the cat gang: الميناء، الرصيف، الصناديق، صندوق، العصابة) is a CLOSED visual world - never use those places, objects or nouns as the setting, the goal, the reveal or the title of any new episode. The current arc lives in its own world (the funfair) and uses only its own places and objects.\n"
                 "CHARACTERS (hard rule): exactly ONE orange cat - Basbusa - in every scene, always wearing the blue scarf; every other cat is cream, grey or black and never wears the scarf.\n")
        user += ("\nLOOP RULE: the LAST scene image_prompt must reuse the SAME location, camera framing, lighting and Basbusa pose/position as the scene 1 image_prompt, "
                 "so the final frame looks almost like the first frame; the only change is a new hint of the cliffhanger (a shadow, an eye, a glow) in the background. "
                 "The last narration ends with the cliffhanger and \"انتظروا الجزء\" + the next ordinal, and nothing after it.")
    FINALE = finale_part(os.environ.get("ARC_DIR", ""), part) == part
    if FINALE:
        user += (f"\nSTORY FINALE: this is part {part}, the LAST episode of this storyline. Resolve the main goal and the main danger from state in a satisfying, warm, clear ending "
                 "(the reveal pays off what earlier parts set up; no new mystery, no cliffhanger, no vote, no question to viewers). "
                 "Do NOT say \"انتظروا الجزء\" and do NOT name a next part. The last narration thanks the viewers warmly in one short sentence and says the story is over (the end), "
                 "in different words from the opening. Ignore every instruction above about the cliffhanger, the next-part naming, the vote, the forced-choice ending and the loop-to-the-opening echo. "
                 "Keep the title with the part number and the word 'الخاتمة'.")
    else:
        user += f"\nThis is part {part}. The closing line MUST name the next part: \"انتظروا الجزء {nxt}!\""
    body = json.dumps({
        "system_instruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"response_mime_type": "application/json"},
    }).encode()
    import retry

    def one_pass() -> str:
        last = None
        for model in MODELS:
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={API_KEY}",
                    data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    out = json.load(r)
                print("script model:", model)
                return out["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as e:  # 503 high demand, 429 quota, etc.
                last = e
                print(f"{model} failed: {e}", flush=True)
                try:
                    print("  body:", e.read().decode()[:700].replace(chr(10), " "), flush=True)
                except Exception:
                    pass
                time.sleep(15)
        raise RuntimeError(f"all Gemini script models failed: {last}")

    used_model = None
    try:
        # Retry Gemini over a long window; leave ~25 min for voice, images, assembly.
        text = retry.call(one_pass, "script", reserve_s=1500, cap_s=10800, spacing_s=240)
    except SystemExit:
        if os.environ.get("ALLOW_WEAK_FALLBACK") != "1":
            raise
        print("ALLOW_WEAK_FALLBACK=1: trying Cloudflare Workers AI")
        text = cloudflare_script(SYSTEM, user)
        used_model = CF_MODELS[0] if text else None
        if not text:
            raise
    episode = json.loads(text)
    # Enforce the viral format: ask Gemini again with the exact problems (up to 3x).
    for fix in range(5):
        issues = problems(episode, recent)
        if not issues:
            break
        print("format issues, regenerating:", issues, flush=True)
        body = json.dumps({
            "system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": user + "\nYour previous draft broke the format: " + "; ".join(issues) + ". Rewrite the whole episode fixing exactly this."}]}],
            "generationConfig": {"response_mime_type": "application/json"}}).encode()
        try:
            episode = json.loads(retry.call(one_pass, "script-fix", reserve_s=1500, cap_s=1200, spacing_s=120))
        except SystemExit:
            break
    if est_seconds(episode) > 39 or len(episode["scenes"]) > 6:
        trim_scenes(episode)
        print("trimmed scenes to fit 29-39s")
    episode["format_issues"] = problems(episode, recent)
    if any(("opening is a question" in i or "forced choice" in i or "must close with" in i) for i in episode["format_issues"]):
        raise SystemExit("opener is a question / starts with ليه, or the forced-choice ending is missing, after retries; no episode is built (slot stays empty): " + "; ".join(episode["format_issues"]))
    episode["opening_line"] = first_sentence(episode["scenes"][0]["narration"])
    if used_model:
        episode["script_model"] = "cloudflare:" + used_model
    if _CFG.get("build_tag"): episode["build_tag"] = _CFG["build_tag"]
    if DANGER_FIRST: episode["danger_first"] = True
    if LOOP_END: episode["loop_end"] = True
    episode["hook_mode"] = "known_char_question" if HOOK_Q else "default"
    episode["part"] = part  # story_type comes straight from the model output
    (ROOT / "episode.json").write_text(json.dumps(episode, ensure_ascii=False, indent=2))
    new_state = {"episode": part, "next": episode.get("cliffhanger") or "", **episode.get("state", {})}
    # The result of the PREVIOUS vote is consumed by this episode; drop it.
    # This episode's own vote question is carried forward for vote.py to count.
    new_state.pop("vote_result", None)
    if VOTE_ON and episode.get("vote"):
        new_state["vote"] = episode["vote"]
    if not VOTE_ON:
        new_state.pop("vote", None)
        episode.pop("vote", None)
        (ROOT / "episode.json").write_text(json.dumps(episode, ensure_ascii=False, indent=2))
    # The storyline name persists across an arc; the model only changes it when
    # a new arc begins. playlist_id always carries over (upload.py owns it).
    if state:
        if "story" not in new_state and state.get("story"):
            new_state["story"] = state["story"]
        # The companion survives the whole arc even if the model omits it once.
        if "companion" not in new_state and state.get("companion"):
            new_state["companion"] = state["companion"]
        if state.get("playlist_id"):
            new_state["playlist_id"] = state["playlist_id"]
    state_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2))
    print("episode:", part, episode["title"], "-", len(episode["scenes"]), "scenes")


if __name__ == "__main__":
    sys.exit(main())
