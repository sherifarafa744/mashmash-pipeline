"""The style reference: what a set is measured against (main 2026-12-17).

The 2026-12-17 15Z short split four ways - {cel_3d: 2, painterly: 1, photoreal: 1,
flat_cartoon: 1} - which is no majority, so verdict() returned ref=None. The recheck compared
each redrawn scene against (None, None), and nothing can pass that: the STYLE FLAG was guaranteed
by the code, not earned by the pictures. The redraw instruction also hard-coded "flat 2D cartoon
art" while the plurality of the set was cel_3d, so it pulled scenes away from the majority and
then had no reference to judge them by.

The reference is now: the label a unanimous set reads, otherwise the style the episode was actually
drawn with, otherwise the majority, otherwise nothing - and with nothing, the recheck says so
instead of failing. main 2026-12-25 tightened the middle rule: a split set is measured against the
intended style, never its own majority, because the 09Z Short's majority WAS the drift (three
cel_3d frames in a watercolor episode) and 3D published as "the rest".
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import stylecheck as sc  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the intended style is read from the descriptor the episode was drawn with
ok(sc.intended_label(0) == "flat_cartoon", f"style 0 maps to {sc.intended_label(0)}")
ok(sc.intended_label(1) == "painterly", f"style 1 maps to {sc.intended_label(1)}")
ok(sc.intended_label(2) == "flat_cartoon", f"style 2 maps to {sc.intended_label(2)}")

# 2. a majority is still the reference, and it is named as such
ref, want, why = sc.reference_for("flat_cartoon", 1)
ok(ref == "flat_cartoon", f"a majority was overridden by the intended style: {ref}")
ok("majority" in why, f"the reference source does not name the majority: {why}")

# 3. no majority: the intended style is the reference, not the drift
ref, want, why = sc.reference_for(None, 0)
ok(ref == "flat_cartoon", f"the no-majority path did not fall back to the intended style: {ref}")
ok("intended" in why, f"the reference source does not name the intended style: {why}")

# 4. the real 15Z split: with the intended style as reference the outliers are the scenes that
#    do not read it, and a redraw that comes back flat passes
labels = {1: "cel_3d", 2: "painterly", 3: "photoreal", 4: "flat_cartoon", 5: "cel_3d"}
outliers = sorted(sn for sn, lab in labels.items() if lab != ref)
ok(outliers == [1, 2, 3, 5], f"outliers against the intended style are {outliers}")
ok(sc.still_off({1: "flat_cartoon", 2: "flat_cartoon"}, [1, 2], ref) == [],
   "a redraw that came back in the intended style was still flagged")
ok(sc.still_off({1: "flat_cartoon", 2: "cel_3d"}, [1, 2], ref) == [2],
   "a redraw that came back cel_3d was not flagged")

# 5. with no reference at all, nothing is failed - and the caller can see there was none
ok(sc.still_off({1: "cel_3d", 2: "photoreal"}, [1, 2], None) == [],
   "a set with no reference was failed against nothing")
_ref, want, why = sc.reference_for(None, 0)
_orig = sc.intended_label
sc.intended_label = lambda idx: None
try:
    ref2, want2, why2 = sc.reference_for(None, 0)
    ok(ref2 is None and "no reference" in why2,
       f"an unknown intended style did not report 'no reference': {(ref2, why2)}")
    ok(sc.still_off({1: "cel_3d"}, [1], ref2) == [],
       "an unknown reference failed the recheck")
finally:
    sc.intended_label = _orig

# 6. the redraw wording follows the reference instead of always asking for flat cartoon
ok(sc.redraw_text(0, "flat_cartoon") == sc.REDRAW,
   "the proven flat wording was replaced")
paint = sc.redraw_text(1, "painterly")
ok("watercolor" in paint.lower(), f"the painterly redraw does not ask for the episode's style: {paint}")
ok("no 3D render" in paint, f"the painterly redraw dropped the negative list: {paint}")

# 7. the mixed-style diagnostic is kept
ref3, counts3, out3 = sc.verdict(labels, {})
ok(ref3 is None, "verdict no longer reports no-dominant-style")
ok(counts3 == {"cel_3d": 2, "painterly": 1, "photoreal": 1, "flat_cartoon": 1},
   f"the counts changed: {counts3}")
ref4, counts4, out4 = sc.verdict({1: "flat_cartoon", 2: "flat_cartoon", 3: "flat_cartoon",
                                  4: "cel_3d"}, {})
ok(ref4 == "flat_cartoon" and out4 == [4], f"the majority case changed: {(ref4, out4)}")

if fails:
    print(f"{len(fails)} style-reference assertion(s) failed")
    raise SystemExit(1)
print("style reference: majority first, intended style second, nothing third - never a guaranteed flag")
