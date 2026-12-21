"""Every cat in a scene must be Basbusa: orange coat, blue scarf (main 2026-12-21).

The 2026-12-21 18Z episode drew five cats in ten scenes and none of them was Basbusa. The cast
note named all five and the build published with the note, because a note is not a flag. This
rule decides the same thing in code from the vision answer's per-cat list and raises a gate flag.
It never stops a publish.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import charcheck as cc  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the five cats from the 2026-12-21 18Z build: every one of them must be flagged
live = [
    {"scene": 2, "cats": [{"coat": "black", "eyes": "amber", "scarf": False}]},
    {"scene": 5, "cats": [{"coat": "cream", "eyes": "blue", "scarf": False}]},
    {"scene": 6, "cats": [{"coat": "black", "eyes": "black", "scarf": False}]},
    {"scene": 8, "cats": [{"coat": "cream", "eyes": "green", "scarf": True}]},
    {"scene": 9, "cats": [{"coat": "orange", "eyes": "amber", "scarf": True}]},
]
flags = cc.cat_palette_flags(live, "Basbusa (orange cat, blue scarf)")
ok(len(flags) == 4, f"the four non-Basbusa cats were not all flagged: {flags}")
ok([f["scene"] for f in flags] == [2, 5, 6, 8], f"wrong scenes flagged: {flags}")
ok(any("scarf" in f["problem"] for f in flags if f["scene"] == 8),
   "the cream cat wearing Basbusa's scarf was not described as such")

# 2. Basbusa herself is not flagged
ok(cc.cat_palette_flags([{"scene": 1, "cats": [{"coat": "orange", "eyes": "amber", "scarf": True}]}]) == [],
   "Basbusa was flagged")

# 3. an orange cat with no scarf is flagged: the scarf is half of who she is
ok(len(cc.cat_palette_flags([{"scene": 3, "cats": [{"coat": "orange", "eyes": "amber", "scarf": False}]}])) == 1,
   "an orange cat with no blue scarf was not flagged")

# 4. an orange cat with green eyes is flagged
ok(len(cc.cat_palette_flags([{"scene": 4, "cats": [{"coat": "orange", "eyes": "green", "scarf": True}]}])) == 1,
   "an orange cat with green eyes was not flagged")

# 5. a non-orange cat the episode's cast names is still flagged, but labelled
named = cc.cat_palette_flags([{"scene": 7, "cats": [{"coat": "grey", "eyes": "black", "scarf": False}]}],
                             "Basbusa and a grey kitten guest")
ok(len(named) == 1 and named[0].get("named_in_cast") is True,
   f"a cast-named guest cat was not flagged with the label: {named}")

# 6. a detail insert holds no cat and is not flagged here
ok(cc.cat_palette_flags([{"scene": 5, "cats": [{"coat": "cream", "eyes": "blue", "scarf": False}]}],
                        "", {5: "detail"}) == [],
   "a detail insert was flagged by the cast rule")

# 7. an answer with no per-cat list says nothing rather than guessing
ok(cc.cat_palette_flags([{"scene": 1, "orange_cats": 1}]) == [],
   "a row without a cats list produced a flag")

if fails:
    print(f"{len(fails)} cat-palette assertion(s) failed")
    sys.exit(1)
print("cat palette: every cat in a scene must be orange with a blue scarf, flagged not blocked")
