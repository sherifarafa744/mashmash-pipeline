"""v3 is the default design, and the flat one stays renderable (main 2026-12-30).

Sherif's own direction from 2026-12-27: "قطة بجسم انسان مثلا معضل", "عاوز بسبوسه بعضلات بطن
واضحه", "اللي فوق بدون لبس احلي". main approved the switch on 2026-12-29 and asked for the old
flat look to stay renderable behind a flag, so a look between the two never has to be rebuilt.
"""
import os
import subprocess
import sys

os.environ.pop("DESIGN", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
os.environ.setdefault("GEMINI_API_KEY", "test")
import character  # noqa: E402
import charcheck  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. v3 is what a build gets when nobody asks for anything else
ok(character.DESIGN == "v3", f"the default design is {character.DESIGN!r}, not v3")
ok("muscular human torso" in character.CHARACTER, "the default character is not the v3 body")
ok("beige trousers" in character.CHARACTER, "v3 lost the trousers that keep the frame publishable")
ok("painted digital illustration" in character.style_text(0), "v3 style is not the painted one")
ok("no legible text in the scene" in character.style_text(0), "v3 style does not ask for no text")
ok(len(character.STYLES) == 1, f"v3 still rotates {len(character.STYLES)} styles")

# 2. the check judges against the same design the build draws
ok("muscular human torso" in charcheck.PROMPT, "the vision prompt still describes the flat kitten")
ok("has_text_overlay: true" in charcheck.PROMPT, "the vision prompt does not ask about written marks")
ok("belly" not in charcheck.TRAITS, f"v3 still expects a cream belly: {charcheck.TRAITS}")
ok(charcheck.identity_issues({"cats": [{"coat": "orange", "eyes": "amber", "eyes_count": 2,
                                        "legs": 4, "scarf": True, "muzzle": "cream",
                                        "fur": "painted"}]}) == ([], []),
   "a painted v3 frame reads off-model")

# 3. DESIGN=flat still renders the design the channel ran before v3
out = subprocess.run([sys.executable, "-c",
                      "import sys; sys.path.insert(0, 'pipeline'); import character as c; "
                      "print(c.CHARACTER); print(len(c.STYLES)); print(c.style_text(0))"],
                     cwd=os.path.join(os.path.dirname(__file__), ".."),
                     env=dict(os.environ, DESIGN="flat"), capture_output=True, text=True)
lines = out.stdout.strip().splitlines()
ok(out.returncode == 0, f"DESIGN=flat does not import: {out.stderr[-200:]}")
ok(lines and "chubby" in lines[0], f"DESIGN=flat lost the flat character: {lines[:1]}")
ok(lines and lines[1] == "3", f"DESIGN=flat lost the three-style rotation: {lines[1:2]}")
ok(len(lines) > 2 and "flat children's-book" in lines[2], f"DESIGN=flat style: {lines[2:3]}")

# 4. an object insert is drawn in the SAME style as the scenes: under v3 the still-life block used
# to say "thick clean outlines, flat colour", which fought the painted style in the same prompt
ins = character.build_prompt(character.scene_description(
    {"caption": "x", "shot": "detail", "image_prompt": "a tin tray on snow"}, still=True), 0, still=True)
ok("flat colour" not in ins, "the v3 insert prompt still asks for flat colour")
ok("painted illustration" in ins, "the v3 insert prompt is not painted")
out2 = subprocess.run([sys.executable, "-c",
                       "import sys; sys.path.insert(0, 'pipeline'); import character as c; "
                       "sc={'caption':'x','shot':'detail','image_prompt':'a tin tray on snow'}; "
                       "print(c.build_prompt(c.scene_description(sc, still=True), 0, still=True))"],
                      cwd=os.path.join(os.path.dirname(__file__), ".."),
                      env=dict(os.environ, DESIGN="flat"), capture_output=True, text=True)
ok("flat colour" in out2.stdout, "DESIGN=flat lost the flat insert wording")

# 5. flux rejects a prompt over 2048 characters with HTTP 400 and the build dies on scene 1:
# the v3 gated build failed exactly that way on 2026-12-30. The ceiling holds, and it is the scene
# text that gives way, never the character or the style.
long_scene = "Basbusa slides down a snowy staircase on a big tin tray at night, " * 20
p_long = character.build_prompt(character.scene_description(
    {"caption": "x", "shot": "wide", "image_prompt": long_scene}), 0)
ok(len(p_long) <= 2048, f"a long scene produced a {len(p_long)}-char prompt; flux caps at 2048")
ok("muscular human torso" in p_long, "the character block was cut instead of the scene")
ok("painted digital illustration" in p_long, "the style block was cut instead of the scene")
ins_long = character.build_prompt(character.scene_description(
    {"caption": "x", "shot": "detail", "image_prompt": long_scene}, still=True), 0, still=True)
ok(len(ins_long) <= 2048, f"a long insert produced a {len(ins_long)}-char prompt")

print("design v3: 19 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
