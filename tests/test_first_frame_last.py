"""Scene 1 is drawn last, in the set's own look (main 2026-12-22).

On the first reverted morning the Short opened on a 3D render while scenes 2-5 were flat vector
cartoon, and scene 1 is the frame the thumbnail is cut from. Scene 1 is drawn after the rest of
the set now, with the episode's look spelled out in its prompt. No extra image, no extra call.
"""
import os, sys
# main 2026-12-30: this test pins the flat design's own rules; v3 is the
# default now, so ask for flat explicitly instead of asserting it by accident.
os.environ.setdefault("DESIGN", "flat")

# the module reads its provider credentials at import time; the test only needs the pure helpers
os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import gen_images as gi  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. the draw order puts scene 1 last and keeps the rest in order
ok(gi.draw_order(5) == [2, 3, 4, 5, 1], f"wrong draw order: {gi.draw_order(5)}")
ok(gi.draw_order(1) == [1], f"a one-scene episode: {gi.draw_order(1)}")
ok(gi.draw_order(0) == [], f"an empty episode: {gi.draw_order(0)}")

# 2. a held pair keeps its shared seed even when it straddles the new order
ep = {"title": "x", "scenes": [{"hold": True}, {"hold": True}, {}, {}, {}]}
seeds = gi.scene_seeds(ep)
ok(seeds[1] == seeds[2], f"scenes 1 and 2 no longer share a seed: {seeds}")
ok(3 not in seeds, f"a non-held scene got a seed: {seeds}")

# 3. scene 1 carries a style sentence, and for a flat episode it names what not to draw
flat = None
for idx in range(0, 6):
    e = gi.first_frame_extra(idx)
    if e and "no 3D render" in e:
        flat = idx
        break
ok(flat is not None, "no style sentence for scene 1 on a flat episode")
ok(gi.first_frame_extra(flat).startswith("Draw this as flat 2D cartoon art"),
   f"the first-frame clause is not the flat one: {gi.first_frame_extra(flat)!r}")

if fails:
    print(f"{len(fails)} first-frame assertion(s) failed")
    sys.exit(1)
print("first frame: drawn last, in the set's own look")
