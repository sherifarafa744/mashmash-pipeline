"""The title names Basbusa, even when the model's own title left her out (main 2026-12-19).

On 2026-12-19 the 18Z slot was lost after three attempts, and in the last attempt every remaining
problem was soft except two hard ones: "title must name بسبوسة" and "title_en must name Basbusa".
A missing name is a wording defect, so it is repaired in front of the rule instead of spending a
fourth text attempt: her name goes where the sentence reads naturally, and not one word of the
model's title, its place name or its part marker is changed.

Run: python3 tests/test_title_repair.py
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import standalone as st  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. a verb-first Arabic title gets the name in front of the verb, not a colon label
t, te, notes = st.repair_title("بتوقف كارثة القصب في سكة حديد المنيا! 🚂🌾", "")
ok(t == "بسبوسة بتوقف كارثة القصب في سكة حديد المنيا! 🚂🌾", f"verb-first title repaired wrongly: {t!r}")
ok(notes and "repaired" in notes[0], f"the repair was not reported: {notes}")

# 2. a title that opens on something else reads as a label, never as a fragment
t, te, notes = st.repair_title("التيار جارف بس بتنقذ طوقها في وادي الريان! 🌊⚡", "")
ok(t == "بسبوسة: التيار جارف بس بتنقذ طوقها في وادي الريان! 🌊⚡",
   f"label form not used where the verb does not lead: {t!r}")

# 3. a title that already names her is left exactly as it is
t, te, notes = st.repair_title("بسبوسة بتكشف سر فوانيس خان الخليلي 🏮🗝️", "")
ok(t == "بسبوسة بتكشف سر فوانيس خان الخليلي 🏮🗝️", f"a named title was changed: {t!r}")
ok(not notes, f"a named title reported a repair: {notes}")

# 4. the part marker and the place survive the repair, because only the front is added to
t, _, _ = st.repair_title("بيت المرايا في رشيد | الجزء 1", "")
ok(t.endswith("| الجزء 1") and "رشيد" in t and t.startswith("بسبوسة"),
   f"the part marker or the place was lost: {t!r}")

# 5. English: a verb-first title keeps its sentence and only the name is added
_, te, notes = st.repair_title("", "Saves the sugarcane train at Minya! | Part 1")
ok(te == "Basbusa saves the sugarcane train at Minya! | Part 1",
   f"English verb-first title repaired wrongly: {te!r}")

# 6. English: anything else reads as a label
_, te, _ = st.repair_title("", "The lanterns of Khan el-Khalili | Part 2")
ok(te == "Basbusa: The lanterns of Khan el-Khalili | Part 2", f"English label form wrong: {te!r}")

# 7. English that already names her is untouched
_, te, notes = st.repair_title("", "Basbusa reveals the lanterns secret")
ok(te == "Basbusa reveals the lanterns secret" and not notes, f"a named English title changed: {te!r}")

# 8. the repair is refused rather than forced when it would break the length limit
long_title = "بتوقف " + "كارثة " * 14 + "في المنيا"
t, _, notes = st.repair_title(long_title, "")
ok(len(long_title) > 95, f"the fixture is not long enough to test the limit: {len(long_title)}")
ok(t == long_title and any("refused" in n for n in notes),
   f"an over-long title was repaired anyway: {len(t)} chars")

# 9. no doubled name, and no "بسبوسة و" shape
ok(not st._title_ok("بسبوسة وبيت المرايا", "بسبوسة بسبوسة وبيت المرايا", "بسبوسة"),
   "a doubled name passed the check")
ok(not st._title_ok("بيت المرايا", "بسبوسة وبيت المرايا", "بسبوسة"),
   "the forbidden 'بسبوسة و' shape passed the check")

# 10. every word the model wrote survives, in order
ok(st._title_ok("مفتاح ضاع في أسوان", "بسبوسة: مفتاح ضاع في أسوان", "بسبوسة"),
   "a faithful repair was rejected")
ok(not st._title_ok("مفتاح ضاع في أسوان", "بسبوسة: مفتاح ضاع في القاهرة", "بسبوسة"),
   "a repair that changed the place passed the check")

# 11. the rule itself still fires when the repair is refused, so nothing is silently loosened
ep = {"title": "بتوقف " + "كارثة " * 14 + "في المنيا", "title_en": "", "scenes": []}
st.repair_titles(ep)
ok("بسبوسة" not in ep["title"], "the refused repair still named her")

if fails:
    print(f"{len(fails)} title-repair assertion(s) failed")
    raise SystemExit(1)
print("title repair: names her when missing, keeps every word, refuses when it cannot read")
