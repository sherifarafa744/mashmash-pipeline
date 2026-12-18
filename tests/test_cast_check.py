"""The cast diagnostic: a cat that is not Basbusa (main 2026-12-18).

The 18Z Karnak episode passed its character check - "one Basbusa with the blue scarf in every
non-insert scene" - while the footage showed a cream cat with green eyes at 14s and a grey
kitten holding the key at 30s. The prompt told the model that other characters are never orange,
so any non-orange cat counted as a legitimate companion, even though that story's cast is one
cat and a crow.

This compares every cat against Basbusa's own description and against the cast named in the
episode. Diagnostic only: it never stops a publish.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import charcheck as cc  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


KARNAK_CAST = "Basbusa (orange cat, blue scarf) and Ghorab (black crow)"

# 1. the two real misses from the Karnak render
misses = [
    {"scene": 14, "orange_cats": 1, "basbusa_has_blue_scarf": True,
     "cats": [{"coat": "cream", "eyes": "green", "scarf": False}]},
    {"scene": 30, "orange_cats": 1, "basbusa_has_blue_scarf": True,
     "cats": [{"coat": "grey", "eyes": "black", "scarf": False}]},
]
notes = cc.cast_problems(misses, KARNAK_CAST)
ok(len(notes) == 2, f"the two Karnak misses were not both caught: {notes}")
ok(any("cream" in n["problem"] for n in notes), f"the cream cat was not named: {notes}")
ok(any("grey" in n["problem"] for n in notes), f"the grey cat was not named: {notes}")

# 2. a deliberate second cat that the episode's cast actually names is not flagged
with_guest = [{"scene": 3, "orange_cats": 1,
               "cats": [{"coat": "orange", "eyes": "amber", "scarf": True},
                        {"coat": "grey", "eyes": "green", "scarf": False}]}]
ok(cc.cast_problems(with_guest, "Basbusa (orange cat) and a grey kitten guest") == [],
   "a cast member was flagged as a stranger")

# 3. a duplicate Basbusa stays a duplicate: the existing rule owns it, the cast note must not
#    invent a stranger out of a second orange cat
dup = [{"scene": 1, "orange_cats": 2, "basbusa_has_blue_scarf": True,
        "cats": [{"coat": "orange", "eyes": "amber", "scarf": True},
                 {"coat": "orange", "eyes": "amber", "scarf": False}]}]
ok(cc.cast_problems(dup, KARNAK_CAST) == [],
   f"a duplicate Basbusa was reported as a stranger: {cc.cast_problems(dup, KARNAK_CAST)}")
ok(cc.violations(dup, ""), "the duplicate Basbusa is no longer a violation")

# 4. a clean set produces nothing
clean = [{"scene": i, "orange_cats": 1, "basbusa_has_blue_scarf": True,
          "cats": [{"coat": "orange", "eyes": "amber", "scarf": True}]} for i in range(1, 6)]
ok(cc.cast_problems(clean, KARNAK_CAST) == [], "a clean set was flagged")

# 5. an orange cat with the wrong eyes is still her, but noted
wrong_eyes = [{"scene": 2, "orange_cats": 1, "basbusa_has_blue_scarf": True,
               "cats": [{"coat": "orange", "eyes": "green", "scarf": True}]}]
n = cc.cast_problems(wrong_eyes, KARNAK_CAST)
ok(len(n) == 1 and "amber" in n[0]["problem"], f"wrong eye colour not noted: {n}")

# 6. answers without the new field are simply skipped, never fatal
ok(cc.cast_problems([{"scene": 1, "orange_cats": 1}], KARNAK_CAST) == [],
   "a row without the cats field broke the diagnostic")

if fails:
    print(f"{len(fails)} cast-check assertion(s) failed")
    raise SystemExit(1)
print("cast check: catches both Karnak misses, spares cast members, leaves duplicates to the stop rule")
