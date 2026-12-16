"""Length is the one defect that cannot be fixed after publishing (main 2026-12-15).

On 2026-12-15 the 18Z episode published at 461 seconds against a 40-45s format: the voice came
back at 457.6s for an 85-word script and every scene stretched to fit. The static check noticed
and published anyway, because a flag is right for a rough edge and wrong for eleven times the
format. These are the three stops that now sit before the upload.

Run: python3 tests/test_length_stops.py   (no network, no keys)
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

os.environ.setdefault("GEMINI_API_KEY", "test")
os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")

import assemble  # noqa: E402
import consistency  # noqa: E402
import gen_voice  # noqa: E402
import mode  # noqa: E402

FAILS = []


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)


# 1. the voice band is measured against the script, not a fixed number
exp85, low85, high85 = gen_voice.voice_band(85)
ok(abs(exp85 - 45.9) < 1, f"85 words should expect about 46s of voice, got {exp85:.1f}")
ok(low85 <= 40 <= high85, f"a 40s voice for 85 words was rejected: band {low85:.0f}-{high85:.0f}")
ok(not (low85 <= 457.6 <= high85), "457.6s of voice passed the band for an 85-word script")
ok(high85 < 100, f"the band reaches {high85:.0f}s, far past a 45s format")
# a long script legitimately needs longer, but never 90s for a 45s slot
exp400, low400, high400 = gen_voice.voice_band(400)
ok(high400 <= 90, f"the band caps at {high400:.0f}s for a 400-word script")
ok(low400 > high85, "the band does not grow with the script at all")

# 1b. the atempo normalisation must actually run on a 49s voice (main 2026-12-16)
ok(gen_voice.tempo_for(41.0) is None, "a 41s voice was normalised when it was already in band")
ok(gen_voice.tempo_for(37.3) is None, "a 37.3s voice was normalised when it was already in band")
_t = gen_voice.tempo_for(49.4)
ok(_t is not None and 0.85 <= _t <= 1.25,
   f"a 49.4s voice needs tempo {_t} and it falls outside the 0.85-1.25 window, so nothing corrects it")
ok(abs(gen_voice.tempo_for(49.4) - 1.205) < 0.01, "the 49.4s voice no longer normalises to about 41s")

# 2. the finished-length stop, at 1.6x the slot target
# the target comes from the mode that decided the format, not from a key episode.json never
# carried: on 2026-12-16 a 43.6s LONG episode was measured against the 22s short limit, the
# length stop fired on a good episode, and the 18Z build died in assemble.
_real_is_long = assemble._mode.is_long
try:
    assemble._mode.is_long = lambda: True
    ok(assemble.slot_target({}) == 45.0,
       "a long slot with no 'long' key in episode.json measured against the short target")
    long_limit = assemble.slot_target({}) * 1.6
    assemble._mode.is_long = lambda: False
    ok(assemble.slot_target({"long": True}) == 22.0, "a short slot measured against the long target")
    short_limit = assemble.slot_target({}) * 1.6
    assemble._mode.is_long = lambda: (_ for _ in ()).throw(RuntimeError("no mode"))
    ok(assemble.slot_target({"long": True}) == 45.0,
       "with the mode unreadable, the recorded field is not used as the fallback")
    assemble._mode.is_long = _real_is_long
finally:
    assemble._mode.is_long = _real_is_long

ok(not (43.0 > long_limit), "a normal 43s long episode would be stopped")
ok(461.2 > long_limit, "a 461s long episode would NOT be stopped")
ok(not (19.0 > short_limit), "a normal 19s short would be stopped")
ok(40.0 > short_limit, "a 40s short would NOT be stopped")
ok("LENGTH STOP" in (ROOT / "pipeline" / "assemble.py").read_text(encoding="utf-8"),
   "assemble.py no longer stops on a finished length over the band")

# 3. a broken Part 1 must not spawn a Part 2
real_long = mode.last_long_row
real_is_long = mode.is_long
try:
    mode.is_long = lambda: True
    mode.last_long_row = lambda: {"part_no": 1, "mystery": {"x": 1}, "duration_s": 461.2}
    ok(mode.long_part() == 1, "a 461s Part 1 still produced a Part 2")
    mode.last_long_row = lambda: {"part_no": 1, "mystery": {"x": 1}, "duration_s": 43.0}
    ok(mode.long_part() == 2, "a normal Part 1 no longer produces its Part 2")
    mode.last_long_row = lambda: None
    ok(mode.long_part() == 1, "no previous episode should start at Part 1")
finally:
    mode.last_long_row = real_long
    mode.is_long = real_is_long

# 4. the Pillow guard carries its reason instead of going silent
real_image = consistency.Image
try:
    consistency.Image = None
    consistency.PILLOW_ERROR = "ImportError: test"
    try:
        consistency.stats(ROOT / "README.md")
        ok(False, "stats() ran without Pillow")
    except RuntimeError as e:
        ok("Pillow" in str(e) and "test" in str(e),
           f"the Pillow failure does not carry its reason: {e}")
finally:
    consistency.Image = real_image

if FAILS:
    print(f"{len(FAILS)} length-stop failures")
    for f in FAILS:
        print("  FAIL:", f)
    sys.exit(1)
print("length stops hold: voice against the script, finished against the slot, no sequel to a broken part")
