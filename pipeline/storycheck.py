"""Story check (Sherif 2026-12-04): gripping AND understandable. Every episode needs a
want, an obstacle, a turn and an ending a stranger can follow with no explanation.

The script step writes the sentence (story_sentence, want, problem). This step shows a
vision model the scene images in order with their captions and asks, first, what story a
viewer would see, then whether the want, the problem and the result are visible.

  python pipeline/storycheck.py   -> writes story_check_report.json, exit 1 on a fail

status in story_check_report.json is pass / fail / not_checked. A vision outage or an
incomplete verdict is NOT CHECKED: exit 0 so the slot still publishes (continuity over
strict review), no rework and no extra images, and the episode is labelled story
unchecked in the log. Only a genuine fail (exit 1) triggers main.py's one rework
(standalone.py rework + new images); a second fail parks the slot through checklist.py.
"""
import base64, json, pathlib, sys, time

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import charcheck  # noqa: E402

PROMPT = """You are a viewer who has never seen this cartoon. Below are the frames of a
silent Short (15-45 seconds, a mystery that may end on an open clue) about Basbusa, a small orange cat with a blue scarf, in order,
each with its on-screen caption. Judge ONLY from the pictures and captions.

1. viewer_sentence: in ONE plain English sentence, say who wants what and what goes
   wrong, as a stranger would understand it. If you cannot tell, say "unclear".
2. want_visible: true only if the pictures/captions make clear what the character wants.
3. problem_visible: true only if the pictures/captions show something going wrong or
   standing in the way (the obstacle).
3b. turn_visible: true only if there is a clear moment where things change (she tries
   something, or something changes the situation).
4. result_visible: true only if the last frames show how it turned out.
5. understandable: true only if a stranger could follow the whole story with no
   explanation (an impressive image alone is NOT a story).
5b. caption_mismatch_frames: a list of the frame numbers whose caption states a key event
   (an item lost, flying away, broken, used) that the picture does NOT show, or that
   contradicts the picture (e.g. "her scarf flies away" while she still wears it).
   Empty list [] if every caption matches its frame.
   A frame whose caption names or states a CLUE (the objects listed in CLUES below) but whose
   picture does not contain that object is a mismatch too: a clue has to be VISIBLE in its
   frame, not only said in the caption. A reaction face or Basbusa's face where the caption
   names an object counts as a mismatch.
6. matches_intended: true if viewer_sentence says roughly the same thing as the
   INTENDED sentence below.

Reply STRICT JSON only:
{"viewer_sentence": "...", "want_visible": true, "problem_visible": true, "turn_visible": true,
 "result_visible": true, "understandable": true, "caption_mismatch_frames": [], "matches_intended": true}"""


# result_visible is not required: the mystery format may end on an open clue (Sherif 2026-12-05)
REQUIRED = ("want_visible", "problem_visible", "turn_visible", "understandable")


def write_report(status, **kw):
    """status is one of pass / fail / not_checked. Never write "pass" for anything the
    model did not actually answer (Sherif: continuity over strict review, but an
    unavailable verdict is recorded as not checked, never as a pass)."""
    rep = {"status": status, "pass": status == "pass"}
    rep.update(kw)
    (ROOT / "story_check_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    return rep


def check() -> int:
    ep = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    intended = (ep.get("story_sentence_en") or "").strip()
    imgs = charcheck.scene_images()
    if not charcheck.API_KEY or not imgs or not intended:
        why = "no API key" if not charcheck.API_KEY else ("no scene images" if not imgs else "no story sentence")
        write_report("not_checked", reason=why)
        print(f"STORY CHECK: NOT CHECKED ({why}) - publish continues, episode labelled story unchecked")
        return 0
    clues = [str(c).strip() for c in (ep.get("clues") or []) if str(c).strip()]
    parts = [{"text": PROMPT + "\nINTENDED: " + intended
              + ("\nCLUES: " + " | ".join(clues) if clues else "")}]
    for i, p in imgs:
        sc = (ep.get("scenes") or [])[i - 1] if i - 1 < len(ep.get("scenes") or []) else {}
        parts.append({"text": f"frame {i}, caption: {sc.get('caption', '')} / {sc.get('caption_en', '')}"})
        mime = "image/jpeg" if p.suffix == ".jpg" else "image/png"
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(p.read_bytes()).decode()}})
    text, last = None, None
    for model in charcheck.MODELS:
        for _ in range(2):
            try:
                text = charcheck.ask(model, parts)
                print("story check model:", model, flush=True)
                break
            except Exception as e:
                last = e
                print(f"{model} failed: {e}", flush=True)
                time.sleep(8)
        if text:
            break
    if not text:
        write_report("not_checked", reason=f"vision call failed: {last}")
        print(f"STORY CHECK: NOT CHECKED (vision call failed: {last}) - publish continues, labelled story unchecked")
        return 0
    try:
        t = text.strip()
        row = json.loads(t[t.find("{"): t.rfind("}") + 1])
        if not isinstance(row, dict):
            raise ValueError("not a JSON object")
    except Exception as e:
        write_report("not_checked", reason=f"unreadable answer: {e}")
        print(f"STORY CHECK: NOT CHECKED (unreadable answer: {e}) - publish continues, labelled story unchecked")
        return 0
    missing = [k for k in REQUIRED if not isinstance(row.get(k), bool)]
    if missing:
        write_report("not_checked", reason="incomplete verdict, missing/non-boolean: " + ", ".join(missing),
                     viewer_sentence=row.get("viewer_sentence"))
        print("STORY CHECK: NOT CHECKED (incomplete verdict: " + ", ".join(missing) +
              ") - publish continues, labelled story unchecked")
        return 0
    fails = [k for k in REQUIRED if row.get(k) is False]
    mism = row.get("caption_mismatch_frames")
    if isinstance(mism, list) and mism:
        fails.append("caption_mismatch_frames=" + ",".join(str(x) for x in mism))
    write_report("fail" if fails else "pass", intended=intended, want=ep.get("want"),
                 problem=ep.get("problem"), viewer_sentence=row.get("viewer_sentence"),
                 answers=row, fails=fails)
    print("STORY CHECK viewer sentence:", row.get("viewer_sentence"))
    if fails:
        print("STORY CHECK: FAIL -", ", ".join(fails))
        return 1
    print("STORY CHECK: pass")
    return 0


def main() -> int:
    try:
        (ROOT / "story_check_report.json").unlink()
    except FileNotFoundError:
        pass
    try:
        return check()
    except Exception as e:  # a crash is "not checked", never a pass and never a rework
        write_report("not_checked", reason=f"checker error: {e}")
        print(f"STORY CHECK: NOT CHECKED (checker error: {e}) - publish continues, labelled story unchecked")
        return 0


if __name__ == "__main__":
    sys.exit(main())
