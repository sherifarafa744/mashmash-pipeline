"""A flag has to mean something the review can see (main 2026-12-25).

Three fixes, each from tonight's 18Z long: its end card came back from a redraw labelled
flat_cartoon and published as a 3D render (one read passed it); its scene 9 caption ("the crow
holds the vibrating iron in sea spray") sat over a close-up of Basbusa's face and was not flagged;
and character_identity was raised on 8 scenes for "unverified: muzzle, belly, fur".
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
import gen_images as gi  # noqa: E402
import stylecheck  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


TMP = pathlib.Path("/tmp/gate_truth_test")
shutil.rmtree(TMP, ignore_errors=True)
(TMP / "scenes").mkdir(parents=True)
for i in range(1, 6):
    (TMP / "scenes" / f"scene{i}.png").write_bytes(b"x")

# --- 1. a frame read twice, disagreeing, does not pass the style check
stylecheck.ROOT = TMP
reads = {"n": 0}


def rows_two_faced(imgs):
    out = []
    for sn, _ in imgs:
        if sn != 1:
            out.append({"scene": sn, "style": "flat_cartoon"})
            continue
        reads["n"] += 1
        label = "cel_3d" if reads["n"] == 1 else ("flat_cartoon" if reads["n"] != 3 else "cel_3d")
        out.append({"scene": sn, "style": label})
    return out


class QuotaOut(Exception):
    pass


gens = []


def gen_one(sn, sc, style_idx, extra):
    gens.append(sn)


sys.modules["gen_images"] = types.SimpleNamespace(QuotaOut=QuotaOut, gen_one=gen_one)
EP = {"silent": True, "scenes": [{"caption": f"c{i}", "image_prompt": f"p{i}"} for i in range(1, 6)]}
(TMP / "episode.json").write_text(json.dumps(EP, ensure_ascii=False))
stylecheck._rows = rows_two_faced
stylecheck.check_and_fix(EP, 0)
ok(gens.count(1) == 2,
   f"a frame that read the wanted style once and something else on the second look was passed: {gens}")

# --- 2. a caption that does not describe its frame is flagged
missing, shows = capmatch._verdicts([
    {"scene": 1, "named": ["the crow", "iron"], "missing": [], "shows": "close-up of a cat face",
     "describes": False},
    {"scene": 2, "named": ["the key"], "missing": [], "shows": "a key on wood", "describes": True},
])
ok(1 in missing, f"a caption that does not describe its frame was not flagged: {missing}")
ok(2 not in missing, f"a caption that does describe its frame was flagged: {missing}")

# --- 3. unverified scenes do not raise character_identity; a real defect still does
verdicts = {"1": "unverified: muzzle, belly, fur", "2": "clean", "3": "detail"}
off = {i: v for i, v in verdicts.items()
       if v not in ("clean", "detail") and not str(v).startswith("unverified")}
unv = sorted(i for i, v in verdicts.items() if str(v).startswith("unverified"))
ok(off == {}, f"an unverified scene counted as a defect: {off}")
ok(unv == ["1"], f"the unverified scenes were not collected: {unv}")

gi.ROOT = TMP
gi._record_character_state(verdicts, [], "test", unverified=unv, defects=off)
state = json.loads((TMP / "scenes" / "character_state.json").read_text())
ok(state.get("unverified") == ["1"], f"the state does not carry the unverified scenes: {state}")
ok(state.get("defects") == {}, f"the state does not carry the defects: {state}")

verdicts2 = {"1": "off-model: coat=grey", "2": "unverified: muzzle"}
off2 = {i: v for i, v in verdicts2.items()
        if v not in ("clean", "detail") and not str(v).startswith("unverified")}
ok(off2 == {"1": "off-model: coat=grey"}, f"a real defect was dropped: {off2}")

# --- 4. the gate flags follow the same split
src = (pathlib.Path(__file__).resolve().parent.parent / "pipeline" / "main.py").read_text()
ok('flags.append("character_unverified")' in src, "main.py never raises character_unverified")
ok('not str(v).startswith("unverified")' in src,
   "main.py still counts an unverified scene as character_identity")

if fails:
    print(f"{len(fails)} gate-truth assertion(s) failed")
    raise SystemExit(1)
print("gate truth: unverified is its own flag, a frame is confirmed twice, a caption must describe it")
