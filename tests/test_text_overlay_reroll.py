"""A signature or watermark inside the frame is a failed frame (main 2026-12-29).

"Treat any detected text overlay as a failed frame and re-roll it, and keep the crop check."
"If a re-roll still returns a mark, keep the frame and flag it rather than dropping the scene,
so a build never stalls on it."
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
import charcheck  # noqa: E402
import gen_images as gi  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/text_overlay_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in (1, 2):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
gi.ROOT = TMP

# every trait either design asks for, so this test is about the overlay and not about DESIGN
CLEAN = [{"coat": "orange", "eyes": "amber", "eyes_count": 2, "legs": 4, "scarf": True,
          "muzzle": "cream", "belly": "cream", "fur": "cartoon"}]

state = {"gen": []}


class QuotaOut(Exception):
    pass


def gen_one(sn, sc, style_idx, extra):
    state["gen"].append((sn, extra))


def install(marks):
    """marks[scene] = the has_text_overlay answer of each successive look at that scene."""
    q = {sn: list(v) for sn, v in marks.items()}

    def vision_rows(imgs, surprise=""):
        out = []
        for sn, _ in imgs:
            marked = q[sn].pop(0) if q.get(sn) else False
            out.append({"scene": sn, "cats": CLEAN, "orange_cats": 1,
                        "basbusa_has_blue_scarf": True, "has_text_overlay": marked})
        return out

    charcheck.vision_rows = vision_rows


EP = {"silent": True,
      "scenes": [{"caption": "c", "shot": "wide", "image_prompt": "p"} for _ in range(2)]}
sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
gi.QuotaOut = QuotaOut
gi.gen_one = gen_one


def run(marks):
    state["gen"] = []
    for i in (1, 2):
        (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")
    install(marks)
    gi.character_fix(EP, 0)
    saved = json.loads((TMP / "scenes" / "character_state.json").read_text(encoding="utf-8"))
    return [sn for sn, _ in state["gen"]], saved


# 1. a marked frame is drawn again with the no-text instruction, and the clean result is kept
draws, saved = run({1: [True, False]})
ok(draws.count(1) == 1, f"the marked scene was not re-rolled: {draws}")
second = [e for sn, e in state["gen"] if sn == 1][-1]
ok("No text" in second and "signature" in second,
   f"the re-roll does not ask for a frame without text: {second!r}")
ok(saved.get("text_overlay") == [], f"a clean re-roll left a flag: {saved.get('text_overlay')}")

# 2. a mark that survives the re-roll keeps the frame and is flagged, never dropped
draws, saved = run({1: [True, True]})
ok(draws.count(1) == 1, f"the surviving mark was re-rolled more than once: {draws}")
ok(saved.get("text_overlay") == [1], f"the surviving mark was not recorded: {saved.get('text_overlay')}")
ok(saved.get("verdicts", {}).get("1") == "clean",
   f"a watermark is not an identity defect and must not read off-model: {saved.get('verdicts')}")

# 3. a clean set is never drawn again
draws, saved = run({})
ok(draws == [], f"a clean set was redrawn: {draws}")
ok(saved.get("text_overlay") == [], f"a clean set carries a flag: {saved.get('text_overlay')}")

print("text overlay re-roll: 6 checks")
if fails:
    raise SystemExit(f"{len(fails)} FAILED")
print("OK")
