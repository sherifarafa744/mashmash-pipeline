"""The English title has to say what the Arabic title says (main 2026-12-28).

Two days in a row the script wrote an English half about a different thing: the 27 Dec long
published «بسبوسة والاتهام في القاهرة» with "Basbusa and the Clock in Cairo", and the 28 Dec long
published «مين يكشف سر ساعة العتبة بالقاهرة؟» with "Who clears Basbusa in Cairo Market?". A concept
word in the Arabic now has to have its equivalent in the English, or the English half is dropped
and the Arabic ships alone with its part marker.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import upload  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


AR = "بسبوسة: مين يكشف سر ساعة العتبة بالقاهرة؟"
AR_PART = AR + " | الجزء 2"
BAD_EN = "Who clears Basbusa in Cairo Market? | Part 2"
GOOD_EN = "Basbusa: The Secret of Ataba's Clock | Part 2"

# 1. the pair that published: the English names neither the secret nor the clock
missing = upload.title_pair_matches(AR, BAD_EN)
ok(any(m.startswith("سر") for m in missing), f"the missing «سر» was not caught: {missing}")
ok(any(m.startswith("ساعة") for m in missing), f"the missing «ساعة» was not caught: {missing}")

# 2. a faithful pair passes; naming the district stands in for the city
ok(upload.title_pair_matches(AR, GOOD_EN) == [], "a faithful English half was rejected")
ok(upload.title_pair_matches("بسبوسة وسر ساعة العتبة", "Basbusa and the Ataba Clock Secret") == [],
   "the Ataba/Cairo place rule does not hold")

# 3. a pair that drops a key word fails
ok(upload.title_pair_matches("بسبوسة وسر ساعة العتبة", "Basbusa and the Ataba Clock") != [],
   "an English half with no 'secret' passed")

# 4. finalize_title drops the English half and keeps the part marker
flags = []
real_flag = upload._flag_title
upload._flag_title = lambda msg, flag=None: flags.append(flag or msg)
try:
    ep = {"standalone": True, "part_no": 2, "setting": "سوق القاهرة"}
    out = upload.finalize_title(ep, AR_PART, BAD_EN)
    ok(out == AR_PART, f"the bad pair did not fall back to the Arabic alone: {out!r}")
    ok("title_pair_dropped" in flags, f"the drop was not flagged: {flags}")

    flags.clear()
    out = upload.finalize_title(ep, AR_PART, GOOD_EN)
    ok(out == f"{AR_PART} | {GOOD_EN}", f"a faithful pair was not published as written: {out!r}")
    ok("title_pair_dropped" not in flags, f"a faithful pair was flagged: {flags}")
finally:
    upload._flag_title = real_flag

# 5. the description carries the music credit once, not once per language
ep = {"standalone": True, "part_no": 2, "title": AR_PART, "title_en": GOOD_EN,
      "music": "Curse of the Scarab"}
title, desc = upload.snippet(ep)
ok(desc.lower().count("kevin macleod") == 0,
   f"the description repeats the music credit: {desc!r}")

# 5. main 2026-12-29: the 09Z Short published Arabic-only because its correct English half said
# "croc" where the concept list only knew "crocodile". A short form of the same word now matches,
# on the first four letters, so dino/dinosaur and hippo/hippopotamus cannot fall the same way.
CROC_AR = "بسبوسة: الحقوا! تمساح نوبي صغير هرب في أسوان! 🐊"
CROC_EN = "Help! A baby croc escaped in Aswan with Basbusa!"
ok(upload.title_pair_matches(CROC_AR, CROC_EN) == [],
   f"the croc Short's own pair is still rejected: {upload.title_pair_matches(CROC_AR, CROC_EN)}")
ok(upload.title_pair_matches("بسبوسة ودينو صغير", "Basbusa and a baby dino") == [],
   "a short form of dinosaur was rejected")
ok(upload.title_pair_matches("بسبوسة والفرس النهر", "Basbusa and the hippo") == [],
   "a short form of hippopotamus was rejected")
ok(any(m.startswith("تمساح") for m in upload.title_pair_matches(CROC_AR, "Basbusa in Aswan")),
   "an English half that names no animal still passed")

if fails:
    print(f"{len(fails)} title-pair assertion(s) failed")
    raise SystemExit(1)
print("title pair: the English half matches the Arabic or it is dropped")
