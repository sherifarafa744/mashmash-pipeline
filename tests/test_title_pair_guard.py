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

# main 2026-12-29 (main's decision): one missing synonym keeps the pair and raises a soft flag;
# two or more, or a missing place, still drops the English half. These four cases are the record:
# the two real failures of 27 and 28 Dec, and the two faithful halves the old rule threw away.
import json
import tempfile

GOOD_AR = "بسبوسة: مين يكشف سر ساعة العتبة بالقاهرة؟"
GOOD_EN2 = "Basbusa: The Secret of Ataba's Clock"
CROC_AR2 = "بسبوسة: الحقوا! تمساح نوبي صغير هرب في أسوان! 🐊"
CROC_EN2 = "Help! A baby croc escaped in Aswan with Basbusa!"
CAT_AR = "تنقذ بسبوسة قطة السيدة زينب | الجزء 1"
CAT_EN = "Basbusa saves Sayeda kitten | Part 1"


def finalize(ar, en, part_no=None):
    ep = {"standalone": True, "part_no": part_no, "setting": "القاهرة"}
    with tempfile.TemporaryDirectory() as tmp:
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            out = upload.finalize_title(ep, ar, en)
            flags = []
            try:
                flags = json.loads(open("gate_flags.json", encoding="utf-8").read()).get("flags") or []
            except OSError:
                flags = []
        finally:
            os.chdir(cwd)
    return out, flags


# a: the 28 Dec failure - two concepts missing - still drops the English half
out, flags = finalize(GOOD_AR, "Who clears Basbusa in Cairo Market?")
ok(out == GOOD_AR, f"a two-concept mismatch did not drop the English half: {out}")
ok("title_pair_dropped" in flags, f"the drop was not flagged: {flags}")

# b: croc - the short form is now known to the concept list, so the pair ships clean
out, flags = finalize(CROC_AR2, CROC_EN2)
ok(out == CROC_AR2 + " | " + CROC_EN2, f"the croc pair was not kept: {out}")
ok("title_pair_dropped" not in flags, f"the croc pair was dropped: {flags}")

# c: kitten - same shape - the pair ships and is flagged soft
out, flags = finalize(CAT_AR, CAT_EN, part_no=1)
ok(out == CAT_AR + " | " + CAT_EN, f"the kitten pair was not kept: {out}")
ok("title_pair_soft" in flags and "title_pair_dropped" not in flags,
   f"the kitten pair was not flagged soft: {flags}")

# d: a faithful pair ships with no flag at all
out, flags = finalize(GOOD_AR, GOOD_EN2)
ok(out == GOOD_AR + " | " + GOOD_EN2, f"a faithful pair was altered: {out}")
ok(flags == [], f"a faithful pair raised a flag: {flags}")

# e: a missing place is hard, even alone
out, flags = finalize("بسبوسة والتمساح في أسوان", "Basbusa and the crocodile")
ok(out == "بسبوسة والتمساح في أسوان", f"a missing place did not drop the English half: {out}")
ok("title_pair_dropped" in flags, f"the place drop was not flagged: {flags}")

if fails:
    print(f"{len(fails)} title-pair assertion(s) failed")
    raise SystemExit(1)
print("title pair: the English half matches the Arabic or it is dropped")
