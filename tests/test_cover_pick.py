"""The cover is a readable frame, and the end card carries both languages (main 2026-12-27).

The 27 Dec 09Z Short's cover was a wide shot: at hqdefault size Basbusa was a speck in the desert.
The picker scored sharpness and exposure only, so a clean wide shot beat a close-up.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import gen_thumbnail as gt  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


A = ("/tmp/a.jpg", 1.0, 900.0)
B = ("/tmp/b.jpg", 2.0, 800.0)
C = ("/tmp/c.jpg", 3.0, 700.0)

# 1. a frame the model calls a cover wins even when a crisper one exists
rows = [{"frame": 1, "subject": "small", "face": False, "cover": False},
        {"frame": 2, "subject": "large", "face": True, "cover": True},
        {"frame": 3, "subject": "medium", "face": True, "cover": False}]
ok(gt._choose_cover([A, B, C], rows) == B, "a readable cover lost to a crisper wide shot")

# 2. no readable cover: fall back to the crispest, which is the old behaviour
rows = [{"frame": 1, "subject": "small", "face": False, "cover": False},
        {"frame": 2, "subject": "small", "face": False, "cover": False}]
ok(gt._choose_cover([A, B], rows) == A, "the fallback is not the crispest frame")

# 3. no vision answer at all: crispest, no crash
ok(gt._choose_cover([A, B, C], None) == A, "an unavailable cover check changed the pick")
ok(gt._choose_cover([], None) is None, "an empty candidate list did not return None")

# 4. the cover prompt asks for size and a readable face, not only sharpness
ok("large" in gt.COVER_PROMPT and "face" in gt.COVER_PROMPT,
   "the cover prompt does not ask for size and a face")
ok("thumbnail" in gt.COVER_PROMPT.lower(), "the cover prompt does not name the phone size")

# 5. the end card carries the English line on the silent slot too
src = os.path.join(os.path.dirname(__file__), "..", "pipeline", "assemble.py")
s = open(src, encoding="utf-8").read()
ok('"" if ep.get("silent") else' not in s,
   "the end card still drops the English line on the silent slot")
ok('end_card_events(endq, (ep.get("end_question_en") or "").strip()' in s,
   "the end card does not pass the English question")

if fails:
    print(f"{len(fails)} cover-pick assertion(s) failed")
    raise SystemExit(1)
print("cover pick: a readable frame wins, and the end card carries both languages")
