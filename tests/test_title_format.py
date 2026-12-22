"""The English half of a title is a phrase about the story, never the channel name (main 2026-12-20).

The 15Z Short on 2026-12-20 published as "بسبوسة: العاصفة شديدة بس السر مدفون في الصحراء البيضاء!
🌪️🏜️ | Basbusa". The Arabic half was right and the English sentence existed
("Basbusa: The storm is fierce but the secret is buried in the White Desert!"), but the pair was
over YouTube's 100 characters, so the all-or-nothing builder fell through to its colon clause -
which for a "Basbusa: ..." sentence is just her name. The English half is now all-or-nothing on a
real phrase, and when the pair will not fit, the Arabic gives way so the whole English sentence can
stay.

Run: python3 tests/test_title_format.py
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import upload as up  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


AR = "بسبوسة: العاصفة شديدة بس السر مدفون في الصحراء البيضاء! 🌪️🏜️"
EN = "Basbusa: The storm is fierce but the secret is buried in the White Desert!"

# 1. the regression itself: no bare channel name after the bar
t = up.fit_title(AR, EN)
ok(not t.endswith("| Basbusa"), f"the English half is still only the channel name: {t!r}")
ok(len(t) <= up.LIMIT, f"the title is over the limit: {len(t)} chars")
ok("بسبوسة" in t, f"her name left the title: {t!r}")

# 2. an English half must be a phrase
ok(not up._english_ok("Basbusa"), "the bare name passed as an English half")
ok(not up._english_ok("Basbusa saves"), "two words passed as an English half")
ok(up._english_ok("Basbusa saves the day"), "a real phrase was rejected as an English half")
ok(not up._english_ok(""), "an empty string passed as an English half")

# 3. a pair that fits keeps both halves whole
short_ar, short_en = "بسبوسة والفوانيس 🏮", "Basbusa and the swinging lanterns"
t = up.fit_title(short_ar, short_en)
ok(t == f"{short_ar} | {short_en}", f"a pair that fits was not kept whole: {t!r}")

# 4. when the Arabic must give way, it keeps her name and whole words, and the English stays whole
long_ar = "بسبوسة: العاصفة شديدة بس السر مدفون في الصحراء البيضاء والعاصفة قربت جدا جدا! 🌪️🏜️"
en_fit = "Basbusa and the White Desert secret"
t = up.fit_title(long_ar, en_fit)
ok(t.endswith("| " + en_fit), f"the full English half was dropped although it could fit: {t!r}")
ok("بسبوسة" in t.split(" | ")[0], f"the Arabic half lost her name: {t!r}")
ok(len(t) <= up.LIMIT, f"the trimmed pair is over the limit: {len(t)}")

# 5. nothing is invented when there is no room at all: the Arabic stands alone
t = up.fit_title(AR, EN)
ok(" | " not in t or up._english_ok(t.split(" | ", 1)[1]),
   f"a title went out with an unusable English half: {t!r}")

# 6. the produced title passes the module's own checks
up.assert_title(t)

# 7. a comma clause is still usable when it is a phrase and the whole sentence will not fit
base7 = "بسبوسة: العاصفة شديدة والسر مدفون في الصحراء البيضاء! 🌪️🏜️"
en7 = "Basbusa runs from the storm, and the secret of the White Desert waits for her"
t = up.fit_title(base7, en7)
ok(len(base7) + 3 + len(en7) > up.LIMIT, "the fixture does not exercise the clause path")
ok(t.endswith("| Basbusa runs from the storm"), f"the comma clause was not used: {t!r}")
ok(len(t) <= up.LIMIT, f"the clause title is over the limit: {len(t)}")

# 8. a two-part title: the English half sits BEFORE the part marker (2026-12-21 18Z)
ep2 = {"opening_line": "بسبوسة في رشيد", "scenes": [{"caption": "بسبوسة"}]}
two_part = "مين هينقذ بسبوسة في رشيد؟ 🪞 | الجزء 1 | Who saves Basbusa in Rashid? 🪞 | Part 1"
ok(up.assert_subject(ep2, two_part) == two_part,
   "a two-part title with its English before the marker was rejected")
try:
    up.assert_subject(ep2, "بسبوسة في رشيد | The mirror house | Part 1")
    ok(False, "a subjectless English half passed on a two-part title")
except SystemExit:
    pass

# 9. when the subject check fails, the part marker survives the fallback
fb = up.finalize_title(ep2, "بسبوسة في رشيد | الجزء 1", "The mirror house | Part 1")
ok(fb.endswith("| الجزء 1"), f"the fallback dropped the part marker: {fb!r}")
ok("Basbusa" not in fb, f"the fallback kept a subjectless English half: {fb!r}")

# 8. a two-part title: the English half sits BEFORE the part marker (2026-12-21 18Z)
ep2 = {"opening_line": "بسبوسة في رشيد", "scenes": [{"caption": "بسبوسة"}]}
two_part = "مين هينقذ بسبوسة في رشيد؟ 🪞 | الجزء 1 | Who saves Basbusa in Rashid? 🪞 | Part 1"
ok(up.assert_subject(ep2, two_part) == two_part,
   "a two-part title with its English before the marker was rejected")
try:
    up.assert_subject(ep2, "بسبوسة في رشيد | The mirror house | Part 1")
    ok(False, "a subjectless English half passed on a two-part title")
except SystemExit:
    pass

# 9. when the subject check fails, the part marker survives the fallback
fb = up.finalize_title(ep2, "بسبوسة في رشيد | الجزء 1", "The mirror house | Part 1")
ok(fb.endswith("| الجزء 1"), f"the fallback dropped the part marker: {fb!r}")
ok("Basbusa" not in fb, f"the fallback kept a subjectless English half: {fb!r}")

# 10. the Arabic is never cut inside a word (2026-12-22 09Z)
LIVE = "بسبوسة بتتسلق عمود الكرنك المستحيل في الأقصر 🏛️🐾"
EN = "Basbusa Climbs the Impossible Karnak Pillar in Luxor 🏛️🐾"
cut = up._trim_to(LIVE, 42)
ok(cut.split()[-1] == "المستحيل", f"the Arabic still ends on a dangling word: {cut!r}")
made = up.fit_title(LIVE, EN)
ok(len(made) <= 100, f"over the limit: {len(made)} {made!r}")
ok(not made.split(" | ")[0].endswith("الأ"), f"the live title would still cut a word: {made!r}")
ok("Basbusa" in made, f"the English half was dropped: {made!r}")

if fails:
    print(f"{len(fails)} title-format assertion(s) failed")
    raise SystemExit(1)
print("title format: the English half is a phrase, and the Arabic gives way to keep it whole")
