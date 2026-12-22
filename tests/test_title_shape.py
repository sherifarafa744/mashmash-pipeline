"""Arabic title: short enough for the English half, and it names the place (main 2026-12-22).

The 18Z title was 56 characters of Arabic, the pair was 135, and the English half was dropped -
so the published title had no English at all. And the checklist wanted an Egyptian place in the
title that the place list never contained (Rashid, Karnak). Both are asked for at script time now.
"""
import json, os, sys, tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import standalone as sd  # noqa: E402
import upload as up
import charcheck as cc  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the live 18Z title is too long for the pair
live = {"title": "بسبوسة: مرايا رشيد بتقفل الباب بس النور بره! 🪞 | الجزء 2"}
res = sd.title_shape_problems(live)
ok(any("characters" in r for r in res), f"the 56-character title was not flagged: {res}")
ok(all(sd.is_soft(r) for r in res), "a title-shape problem is not soft")

# 2. a short title with a place passes
ok(sd.title_shape_problems({"title": "بسبوسة ومرايا رشيد 🪞", "title_en": "Basbusa in Rashid"}) == [],
   "a short titled place was flagged")

# 3. a short title with no place is flagged
res = sd.title_shape_problems({"title": "بسبوسة والمراية اللي بتضحك 🪞"})
ok(any("place" in r for r in res), f"a placeless title was not flagged: {res}")

# 4. Rashid and Karnak are places now, not unknown words
ok(sd.title_shape_problems({"title": "بسبوسة في رشيد 🪞", "title_en": "Basbusa in Rashid"}) == [], "رشيد was not recognised as a place")
ok(sd.title_shape_problems({"title": "بسبوسة فوق عمود الكرنك 🏛️", "title_en": "Basbusa climbs Karnak"}) == [],
   "الكرنك was not recognised as a place")

# 5. Even short Arabic needs a short English phrase, including the part markers.
short = {"title": "بسبوسة في رشيد | الجزء 2", "title_en": "Basbusa solves the mystery in Rashid | Part 2"}
ok(sd.title_shape_problems(short, 2) == [], "a fitting bilingual pair was flagged")
long_en = dict(short, title_en="Basbusa " + "finds a clue in the Rashid mirror room " * 3 + " | Part 2")
ok(any("bilingual title" in msg for msg in sd.title_shape_problems(long_en, 2)), "an oversized pair passed")

# 6. The prompt excludes birds, not black cats.
rows = [{"scene": 2, "cats": [{"coat": "black", "eyes": "amber", "scarf": False}]}]
cast = "Basbusa (orange cat, blue scarf) and Ghorab (black crow)"
ok("Never include him or any other bird" in cc.PROMPT, "the crow exception is absent")
ok(len(cc.cat_palette_flags(rows, cast)) == 1, "a crow in the cast hid a real black cat")

# 7. An oversized pair cannot reach the uploader Arabic-only. Both markers survive.
flags = []
up._flag_title = lambda reason, flag="title": flags.append(flag)
ar, en = up.fallback_title_pair("بيت في رشيد", 2)
ok((ar, en) == ("بسبوسة في رشيد | الجزء 2", "Basbusa in Rashid | Part 2"), "wrong fallback")
ok(up.complete_title_pair(ar, en, 2), "the fallback itself would fail")
ok(up.finalize_title({"standalone": True, "setting": "بيت في رشيد", "part_no": 2},
                     long_en["title"], long_en["title_en"]) == f"{ar} | {en}", "uploader dropped English")
ok(flags == ["title_fallback"], "fallback was not flagged")
ok(not up.complete_title_pair(ar, en, 0), "part markers leaked into a regular Short")
ok(up.complete_title_pair(*up.fallback_title_pair("مكان غير معروف")), "the unknown-place fallback failed")

# 8. Main retries the model three times before substituting the bilingual fallback.
# The story gate is stubbed except for the real title validator. No network or publish.
def make_script(pair, part_no):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        premise = {"id": "rashid-mirror-room", "setting": "بيت في رشيد"}
        last = {"mystery": {"premise_id": premise["id"], "title": "مرايا رشيد"}}
        (root / "premises.json").write_text(json.dumps({"premises": [premise]}))
        script = dict(title=pair[0], title_en=pair[1],
                      scenes=[{"caption": "مرايا رشيد", "narration": "مرايا رشيد"}])
        with patch.multiple(sd, ROOT=root, ensure_premises=lambda: None,
                            pick_premise=lambda: (premise, None, None),
                            recent_episodes=lambda *a: [], title_shape=lambda: ("hook", "an action"),
                            problems=lambda ep: sd.title_shape_problems(ep, part_no),
                            same_day_world=lambda ep: [], fix_speakers=lambda ep: None,
                            fix_clue_mapping=lambda ep: None, vary_insert_framing=lambda ep: None,
                            fix_caption_frames=lambda ep: None), \
             patch.multiple(sd.mode, long_part=lambda: part_no, is_long=lambda: bool(part_no),
                            is_speaking=lambda: bool(part_no), last_long_row=lambda: last), \
             patch.object(sd, "one_pass", return_value=json.dumps(script)) as model:
            sd.main()
            saved = json.loads((root / "episode.json").read_text())
            return saved, [c.args[0] for c in model.call_args_list]

for pn in (0, 1, 2):
    saved, requests = make_script(("بسبوسة " * 12, ""), pn)
    expected_ar, expected_en = up.fallback_title_pair("بيت في رشيد", pn)
    final_title, _ = up.snippet(saved)
    ok(len(requests) == 3 and "keep it to 55" in requests[1], "the bad title was not re-asked twice")
    ok("Arabic at most 55 characters" in requests[0], "Arabic budget missing from the first request")
    ok(saved.get("title_fallback") is True and final_title == f"{expected_ar} | {expected_en}",
       f"script-time fallback did not survive to upload for part {pn}")
valid_pair = (short["title"], short["title_en"])
saved, requests = make_script(valid_pair, 2)
ok(len(requests) == 1 and not saved.get("title_fallback"), "valid bilingual pair fell back")
ok(up.snippet(saved)[0] == " | ".join(valid_pair), "valid title changed at upload")

if fails:
    print(f"{len(fails)} title-shape assertion(s) failed")
    sys.exit(1)
print("title shape: short Arabic with a place, and the crow is not a cat")
