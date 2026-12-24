"""The fallback title carries an event, not only a place (main 2026-12-24).

"عنوان الـfallback ضعيف: «بسبوسة في بورسعيد» اسم مكان بس، من غير hook. خلي الـfallback يحمل موقف من
القصة (مثال: «بسبوسة والنورس في بورسعيد | Basbusa and the Gull in Port Said»)". The thing is read
off the premise's own danger_kind and id: no model call at the last minute before a slot.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import upload as up  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


SEAGULL = {"id": "port-said-ferry-seagull",
           "setting": "على حافة معدية بورفؤاد في بورسعيد",
           "danger_kind": "نورس طماع ومزعج يصر على خطف الطعام (شرير صغير، مش خطير)",
           "villain": True}
FLOOD = {"id": "mansoura-bakery-flood",
         "setting": "فرن بلدي في حارة منصورية وقت الفجر",
         "danger_kind": "ميه غرقانة وسقف طيني بيهد (طبيعة)"}

# 1. the thing is read off the premise, with the definite article Arabic needs
ar, en = up.title_thing(SEAGULL)
ok(ar == "النورس", f"the Arabic thing is wrong: {ar!r}")
ok(en == "Seagull", f"the English thing is wrong: {en!r}")

# 2. the pair carries the event and still fits every title rule
pair = up.fallback_title_pair(SEAGULL["setting"], None, ar, en)
ok(pair[0] == "بسبوسة والنورس في بورسعيد", f"the Arabic fallback lost the event: {pair[0]!r}")
ok(pair[1] == "Basbusa and the Seagull in Port Said", f"the English half is wrong: {pair[1]!r}")
ok(up.complete_title_pair(*pair), f"the pair breaks the title rules: {pair}")
for pn in (1, 2):
    ok(up.complete_title_pair(*up.fallback_title_pair(SEAGULL["setting"], pn, ar, en), pn),
       f"the part-{pn} fallback breaks the title rules")

# 3. a substance instead of an antagonist keeps the place-only pair, so both halves still agree
ar2, en2 = up.title_thing(FLOOD)
ok(ar2 == "", f"a substance was used as the title's thing: {ar2!r}")
pair2 = up.fallback_title_pair(FLOOD["setting"], None, ar2, en2)
ok(pair2[0] == "بسبوسة في المنصورة", f"the place-only fallback changed: {pair2[0]!r}")
ok("Flood" not in pair2[1], f"a one-sided thing leaked into the English half: {pair2[1]!r}")
ok(up.complete_title_pair(*pair2), f"the place-only pair breaks the rules: {pair2}")

# 4. a thing on one half only is dropped, never half-applied
pair3 = up.fallback_title_pair(SEAGULL["setting"], None, "النورس", "")
ok(pair3[0] == "بسبوسة في بورسعيد", f"a one-sided thing was applied to the Arabic half: {pair3[0]!r}")

# 5. no premise at all still produces a publishable pair
pair4 = up.fallback_title_pair("مكان غير معروف")
ok(up.complete_title_pair(*pair4), f"the bare fallback broke: {pair4}")

# 6. the upload path's own fallback reads the thing the script step stored on the episode
ep = {"setting": SEAGULL["setting"], "premise_id": "port-said-ferry-seagull",
      "title_thing": "النورس", "title_thing_en": "Seagull", "standalone": True}
up._flag_title = lambda *a, **k: None
title = up.finalize_title(ep, "بسبوسة: " + "عنوان طويل جدا " * 8,
                         "Basbusa: " + "a very long English half " * 5)
ok("النورس" in title, f"the upload fallback dropped the stored thing: {title!r}")
ok("|" in title and "Basbusa" in title, f"the upload fallback lost a half: {title!r}")

print("title thing: 6 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
