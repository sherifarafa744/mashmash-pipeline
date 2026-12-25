"""The pass results are written into episode.json (main 2026-12-25).

"وابعتهالي الأرقام من episode.json": the per-attempt lines of the style, caption and character
passes live in the job log, and GitHub truncates that step ("This step has been truncated due to
its large size"). After the 09Z build the review could not read which scenes were redrawn or how
many attempts each took. episode.json is committed with the episode and assemble.py keeps unknown
keys, so the numbers are written there.
"""
import json
import os
import pathlib
import shutil
import sys

os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import gen_images as gi  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/episode_checks_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
gi.ROOT = TMP

EP = {"scenes": [{"caption": "c1"}], "art_style_idx": 1, "title": "t"}
(TMP / "episode.json").write_text(json.dumps(EP, ensure_ascii=False))

# 1. no state files at all: nothing is invented, the episode is left alone
gi._save_checks(EP)
ok("checks" not in EP, "a build with no state files wrote a checks block")

# 2. the three states are carried, with the style numbers the review needs
(TMP / "scenes" / "style_state.json").write_text(json.dumps({
    "reference": "painterly", "reference_source": "the episode's intended style",
    "three_d": [1, 3, 5], "redrawn": [1, 3], "attempts": {"1": 2, "3": 2}, "still_off": [1, 3],
    "final": {"three_d": [5], "redrawn": [5], "attempts": {"5": 2}, "still_off": []}},
    ensure_ascii=False))
(TMP / "scenes" / "caption_match_state.json").write_text(json.dumps(
    {"checked": 5, "rewritten": [2], "redrawn": [], "still_off": []}))
(TMP / "scenes" / "character_state.json").write_text(json.dumps(
    {"verdicts": {"1": "clean", "4": "detail: a cat in an object insert"}, "redrawn": [4]}))
gi._save_checks(EP)
saved = json.loads((TMP / "episode.json").read_text())
ch = saved.get("checks") or {}
ok(ch.get("style", {}).get("three_d") == [1, 3, 5],
   f"the 3D scenes were not saved: {ch.get('style')}")
ok(ch.get("style", {}).get("attempts") == {"1": 2, "3": 2},
   f"the attempt counts were not saved: {ch.get('style')}")
ok(ch.get("style", {}).get("final", {}).get("attempts") == {"5": 2},
   "the final-art pass was not saved")
ok(ch.get("caption_match", {}).get("rewritten") == [2], "the caption result was not saved")
ok(ch.get("character", {}).get("redrawn") == [4], "the character result was not saved")

# 3. the rest of the episode survives the write
ok(saved.get("title") == "t" and saved.get("art_style_idx") == 1,
   "writing the checks dropped the episode's own fields")
ok(saved.get("scenes") == [{"caption": "c1"}], "the scenes were lost")

# 4. a rewritten caption (capmatch edits ep in place) reaches the file with the checks
EP["scenes"][0]["caption"] = "rewritten to match the frame"
gi._save_checks(EP)
saved = json.loads((TMP / "episode.json").read_text())
ok(saved["scenes"][0]["caption"] == "rewritten to match the frame",
   "a rewritten caption did not reach episode.json")

# 5. an unreadable state file never costs the build
(TMP / "scenes" / "style_state.json").write_text("{not json")
gi._save_checks(EP)  # must not raise

if fails:
    print(f"{len(fails)} episode-checks assertion(s) failed")
    raise SystemExit(1)
print("episode checks: the style, caption and character numbers are saved with the episode")
