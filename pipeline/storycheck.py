"""Story check (Sherif 2026-12-04): gripping AND understandable. Every episode needs a
want, an obstacle, a turn and an ending a stranger can follow with no explanation.

The script step writes the sentence (story_sentence, want, problem). This step shows a
vision model the scene images in order with their captions and asks, first, what story a
viewer would see, then whether the want, the problem and the result are visible.

  python pipeline/storycheck.py   -> writes story_check_report.json, exit 1 on a fail

A vision outage warns and passes (an API outage must not cost a slot). main.py runs one
rework (standalone.py rework + new images) on a fail; a second fail parks the slot
through checklist.py.
"""
import base64, json, pathlib, sys, time

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import charcheck  # noqa: E402

PROMPT = """You are a viewer who has never seen this cartoon. Below are the frames of a
silent 15-22 second Short about Basbusa, a small orange cat with a blue scarf, in order,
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
6. matches_intended: true if viewer_sentence says roughly the same thing as the
   INTENDED sentence below.

Reply STRICT JSON only:
{"viewer_sentence": "...", "want_visible": true, "problem_visible": true, "turn_visible": true,
 "result_visible": true, "understandable": true, "matches_intended": true}"""


def main() -> int:
    ep = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    intended = (ep.get("story_sentence_en") or "").strip()
    imgs = charcheck.scene_images()
    if not charcheck.API_KEY or not imgs:
        print("STORY CHECK: skipped (no key or no images) - WARN, continuing")
        return 0
    parts = [{"text": PROMPT + "\nINTENDED: " + intended}]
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
        print(f"STORY CHECK: vision call failed ({last}) - WARN, continuing")
        return 0
    try:
        s = text.strip()
        row = json.loads(s[s.find("{"): s.rfind("}") + 1])
    except Exception as e:
        print(f"STORY CHECK: unparseable answer ({e}) - WARN, continuing")
        return 0
    fails = [k for k in ("want_visible", "problem_visible", "turn_visible", "result_visible", "understandable")
             if row.get(k) is False]
    report = {"intended": intended, "want": ep.get("want"), "problem": ep.get("problem"),
              "viewer_sentence": row.get("viewer_sentence"), "answers": row, "fails": fails,
              "pass": not fails}
    (ROOT / "story_check_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    print("STORY CHECK viewer sentence:", row.get("viewer_sentence"))
    if fails:
        print("STORY CHECK: FAIL -", ", ".join(fails))
        return 1
    print("STORY CHECK: pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
