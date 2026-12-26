"""Every scene carries a sentence, and a glossy frame is not flat (main 2026-12-26).

Two regressions from the 26 Dec 09Z Short, both seen in the frames: captions on 2 of 5 scenes
because the script pass emptied any caption it could not match, and a style read that called a
glossy 3D frame flat.
"""
import json
import os
import pathlib
import shutil
import sys
import types

os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import capmatch  # noqa: E402
import stylecheck  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/caption_coverage_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in (1, 2):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
capmatch.ROOT = TMP
capmatch.STATE = TMP / "scenes" / "caption_match_state.json"
sys.modules["mode"] = types.SimpleNamespace(is_speaking=lambda: False)

EP = {"scenes": [
    {"caption": "", "image_prompt": "a cat on a wall", "shot": "wide"},
    {"caption": "القطة شافت الإبريق الذهبي", "image_prompt": "a pot", "shot": "detail"},
]}
(TMP / "episode.json").write_text(json.dumps(EP, ensure_ascii=False))
capmatch._rows = lambda imgs, scenes: [
    {"scene": 1, "named": [], "missing": [], "shows": "an orange cat on a stone wall",
     "describes": True},
    {"scene": 2, "named": [], "missing": [], "shows": "a golden pot", "describes": True},
]
capmatch._text_call = lambda prompt: json.dumps(
    {"caption": "قطة برتقالية واقفة على الحيطة الحجرية",
     "caption_en": "an orange cat on a stone wall"}, ensure_ascii=False)

state = capmatch.fix(EP, 0)
ok((EP["scenes"][0].get("caption") or "").strip() != "",
   f"a scene with no caption was left empty: {EP['scenes'][0]}")
ok(state.get("blank") == [1], f"the blank scene was not recorded: {state}")
ok(1 in (state.get("rewritten") or []), f"the written caption was not recorded: {state}")
saved = json.loads((TMP / "episode.json").read_text())
ok((saved["scenes"][0].get("caption") or "").strip() != "",
   "the written caption did not reach episode.json")

# a narrated slot cannot invent a voice line, so it reports instead of writing
sys.modules["mode"] = types.SimpleNamespace(is_speaking=lambda: True)
EP2 = {"scenes": [{"caption": "", "image_prompt": "x", "shot": "wide"}]}
(TMP / "episode.json").write_text(json.dumps(EP2, ensure_ascii=False))
state2 = capmatch.fix(EP2, 0)
ok((EP2["scenes"][0].get("caption") or "") == "",
   "a narrated slot wrote a caption that has no voice")
ok(state2.get("blank") == [1], f"the narrated blank scene was not recorded: {state2}")

# the script pass never empties a caption any more
src = (pathlib.Path(__file__).resolve().parent.parent / "pipeline" / "standalone.py").read_text()
ok('scenes[sn - 1]["caption"] = ""' not in src, "the script pass can still empty a caption")
ok("caption kept for the frame pass" in src, "the keep-the-caption line is missing")

# the style prompt judges the characters, not the background
ok("characters THEMSELVES" in stylecheck.PROMPT,
   "the cel_3d definition does not name the characters")
ok("not the background" in stylecheck.PROMPT,
   "the flat definition still judges the background")

if fails:
    print(f"{len(fails)} caption-coverage assertion(s) failed")
    raise SystemExit(1)
print("caption coverage: every scene gets a sentence, and a glossy frame is cel_3d")
