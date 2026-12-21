"""A silent slot never carries narration (main 2026-12-21).

The 2026-12-21 15Z build died three attempts in a row on "scene N has narration (silent format
has no voice)". The brief already said "no voiceover, no spoken narration", but that line sat late
in a long prompt while the JSON schema still showed a narration field, so the model filled it. The
prohibition now comes first, and a script that still carries narration is made silent instead of
losing the slot - the caption rules still have to pass, so a story that lived only in the
narration fails on its captions.

Run: python3 tests/test_silent_brief.py
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import standalone as st  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the brief opens with the prohibition, and names what a silent scene may carry
ok(st.silent_prefix(False).startswith("SILENT EPISODE - READ THIS FIRST"),
   f"the silent brief does not lead: {st.silent_prefix(False)[:60]!r}")
for word in ("narration", "caption_en", "image_prompt"):
    ok(word in st.silent_prefix(False), f"the silent brief does not mention {word}")
ok(st.silent_prefix(True) == "", "a speaking episode was given the silent brief")

# 2. narration written anyway is dropped, and everything else survives
ep = {"scenes": [
    {"caption": "بسبوسة شافت الفانوس", "caption_en": "Basbusa saw the lantern",
     "image_prompt": "a lantern in the alley", "shot": "wide", "narration": "بسبوسة شافت الفانوس"},
    {"caption": "الفانوس طار", "caption_en": "The lantern flew",
     "image_prompt": "a lantern rising", "shot": "close-up", "narration": "الفانوس طار"},
]}
n = st.strip_silent_narration(ep)
ok(n == 2, f"the strip counted {n} scenes, not 2")
ok(all("narration" not in sc for sc in ep["scenes"]), "a scene kept its narration")
ok(ep["scenes"][0]["caption"] == "بسبوسة شافت الفانوس" and
   ep["scenes"][1]["caption_en"] == "The lantern flew" and
   ep["scenes"][1]["image_prompt"] == "a lantern rising",
   "the strip touched something other than the narration")

# 3. a clean silent script is left alone, and the strip is idempotent
ok(st.strip_silent_narration(ep) == 0, "a second pass still found narration")
ok(st.strip_silent_narration({"scenes": [{"caption": "x"}]}) == 0, "a scene with no narration was counted")

# 4. the rule itself still exists, so narration that somehow survives is still a problem
import inspect
src = inspect.getsource(st.problems)
ok("silent format has no voice" in src, "the silent-narration rule was removed instead of the cause")

if fails:
    print(f"{len(fails)} silent-brief assertion(s) failed")
    raise SystemExit(1)
print("silent brief: the prohibition leads, and narration written anyway is dropped, not published")
