"""No emoji is ever burned into the frame (main 2026-12-24).

Tonight's end card burned 🐾 as an empty box in both lines: the episode's caption font has no glyph
for it, and a tofu box on the last frame reads as a broken video. "أي إيموجي مش مدعوم في الخط يتشال
من النص المحروق قبل الحرق ويفضل في وصف يوتيوب."
"""
import os
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import assemble  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the live end question loses the paw and keeps every word
q = "مين تفتكر صاحب أثر القدم الغريب؟ 🐾 | Whose mystery paw print is that? 🐾"
out = assemble.burnable(q)
ok("🐾" not in out, f"the paw survived: {out!r}")
ok("مين تفتكر صاحب أثر القدم الغريب؟" in out, f"the Arabic question was damaged: {out!r}")
ok("Whose mystery paw print is that?" in out, f"the English half was damaged: {out!r}")

# 2. a caption emoji goes, the sentence stays whole
ok(assemble.burnable("بسبوسة شافت الريشة 🌊 في الدرج") == "بسبوسة شافت الريشة في الدرج",
   f"a caption emoji was handled wrong: {assemble.burnable('بسبوسة شافت الريشة 🌊 في الدرج')!r}")

# 3. Arabic diacritics, RLM and normal punctuation are not touched
keep = "بسبوسة قالت: «الريشة» — ٥ دقايق"
ok(assemble.burnable(keep) == keep, f"ordinary text was changed: {assemble.burnable(keep)!r}")

# 4. only the Text field of a Dialogue line is cleaned, and a comma inside it survives
line = ("Dialogue: 0,0:00:00.12,0:00:03.47,CapLineAr,,0,0,0,,"
        "{\\an2\\pos(540,240)}نورس ضخم، ينزل 🐾 على سور المعدية")
fixed = assemble.burnable_line(line)
ok("🐾" not in fixed, f"the emoji survived in the .ass line: {fixed!r}")
ok(fixed.startswith("Dialogue: 0,0:00:00.12,0:00:03.47,CapLineAr,,0,0,0,,"),
   f"the line's fields were moved: {fixed!r}")
ok("نورس ضخم، ينزل على سور المعدية" in fixed, f"the comma inside the text was cut: {fixed!r}")

# 5. a style line is left alone
ok(assemble.burnable_line("Style: Default,Noto Kufi Arabic,54") ==
   "Style: Default,Noto Kufi Arabic,54", "a non-Dialogue line was rewritten")

# 6. the written .ass file carries no emoji, and episode.json keeps it for the description
tmp = pathlib.Path(tempfile.mkdtemp())
old_root = assemble.ROOT
assemble.ROOT = tmp
ep = {"silent": True, "scenes": [{"caption": "بسبوسة شافت الريشة في الدرج"}]}
try:
    path = assemble.build_ass(ep, [3.0], 0.0, end_events=[
        "Dialogue: 1,0:00:02.00,0:00:03.00,CapOne,,0,0,0,,{\\an2\\pos(540,1560)}"
        "مين تفتكر صاحب أثر القدم الغريب؟ 🐾"])
    body = pathlib.Path(path).read_text(encoding="utf-8")
    ok("🐾" not in body, "an emoji reached the written .ass file")
    ok("مين تفتكر صاحب أثر القدم الغريب؟" in body, "the question was lost from the .ass file")
finally:
    assemble.ROOT = old_root
    shutil.rmtree(tmp, ignore_errors=True)

print("burn emoji: 6 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
