"""A 3D set is never its own reference, and gloss does not make flat art 3D (main 2026-12-26).

The 26 Dec 18Z long shipped ten frames with bold black outlines and flat fills, and the tightened
style rule labelled every one of them cel_3d - then the unanimous-majority clause made cel_3d the
reference, so nothing was redrawn and no style flag was raised.
"""
import os
# main 2026-12-30: this test pins the flat design's own rules; v3 is the
# default now, so ask for flat explicitly instead of asserting it by accident.
os.environ.setdefault("DESIGN", "flat")
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import stylecheck as sc  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. a set that is 3D everywhere does not pass as its own reference in a non-3D episode
ref, want, why = sc.reference_for("cel_3d", 1, {"cel_3d": 10})
ok(ref == "painterly", f"a fully 3D set became its own reference: {ref}")
ok("never its own reference" in why, f"the reference source does not say why: {why}")

# 2. the intended style decides even then: style 0 is a flat episode, so a 3D set is measured
#    against flat and every frame becomes an outlier
ref, want, why = sc.reference_for("cel_3d", 0, {"cel_3d": 10})
ok(ref == "flat_cartoon", f"a flat-intended episode took a 3D reference: {ref}")

# 3. a unanimous flat set still speaks for itself
ref, want, why = sc.reference_for("flat_cartoon", 1, {"flat_cartoon": 10})
ok(ref == "flat_cartoon", f"a unanimous flat set was overridden: {ref}")

# 4. the prompt judges the characters, not the background
ok("characters THEMSELVES" in sc.PROMPT, "the cel_3d definition does not name the characters")
ok("not the background" in sc.PROMPT, "the flat definition still judges the background")
ok("When you hesitate" not in sc.PROMPT, "the prompt still resolves every doubt toward 3D")
ok("answer flat_cartoon even when they are softly shaded" in sc.PROMPT,
   "the prompt does not say that outlined characters stay flat")

if fails:
    print(f"{len(fails)} 3D-guard assertion(s) failed")
    raise SystemExit(1)
print("3D guard: a 3D set is never its own reference, and outlines keep a frame flat")
