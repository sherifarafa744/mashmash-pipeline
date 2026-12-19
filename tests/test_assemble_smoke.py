"""Run assemble.py for real on a tiny fixture and check the mp4 that comes out.

Written after the 2026-12-14 09Z run died at 06:11:48 on an UnboundLocalError inside the per-scene
loop: the plan arithmetic had unit tests, the assembly itself had never been executed. Run this
before committing anything that touches pipeline/assemble.py, the shot loop, the crossfades, the
captions or the audio mix.

    python3 tests/test_assemble_smoke.py            # the silent short shape, ~40s
    python3 tests/test_assemble_smoke.py --long     # the long slot shape too, ~3 min

It is deliberately NOT wired into the workflow: a 40-second render on every run is noise on the
runner. It is a manual gate, and the reason it lives in the repo rather than on one machine is
that the guard should survive whoever picks the pipeline up next.
"""
import json, os, pathlib, shutil, subprocess, sys

REPO = pathlib.Path(__file__).resolve().parent.parent
ROOT = pathlib.Path("/tmp/smoke_root")
n = 0
def ok(c, m):
    global n
    assert c, m
    n += 1


def build_fixture(scenes: int, silent: bool) -> pathlib.Path:
    shutil.rmtree(ROOT, ignore_errors=True)
    (ROOT / "scenes").mkdir(parents=True)
    shutil.copytree(REPO / "pipeline", ROOT / "pipeline",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(REPO / "config.json", ROOT / "config.json")
    from PIL import Image, ImageDraw
    for i in range(1, scenes + 1):
        im = Image.new("RGB", (1024, 1024), (40 + 20 * i, 90, 150))
        d = ImageDraw.Draw(im)
        d.ellipse((200, 260, 760, 820), fill=(235, 130, 40))
        d.text((60, 60), f"scene {i}", fill=(255, 255, 255))
        im.save(ROOT / "scenes" / f"scene{i}.png")
    ep = {
        "title": "قصة اختبار التجميع", "title_en": "An assembly smoke test",
        "scenes": [{"shot": "wide", "caption": f"سطر {i}",
                    "narration": f"سطر تجريبي رقم {i} عن الحركة في الشارع"} for i in range(1, scenes + 1)],
        "silent": silent, "narrated": not silent, "standalone": True, "part_no": 1,
        "end_question": "مين اللي عمل كده؟", "end_question_en": "Who did it?",
        "music": "Curse of the Scarab", "shock_scene": 2, "tight_cut": True,
    }
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
    if not silent:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "sine=frequency=320:duration=8", "-ac", "2", "-ar", "44100",
                        str(ROOT / "voice_clean.wav")], check=True)
    return ROOT


def run(env_extra: dict):
    env = {**os.environ, "PUBLISH_AT": "2026-12-14T09:00:00.000Z",
           "STORY_STATE": "story_state_standalone.json", "ARC_DIR": "arcstandalone", **env_extra}
    return subprocess.run([sys.executable, str(ROOT / "pipeline" / "assemble.py")],
                          cwd=str(ROOT), env=env, capture_output=True, text=True)


def probe(path: pathlib.Path) -> dict:
    return json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-show_entries", "stream=width,height", "-of", "json", str(path)],
        capture_output=True, text=True, check=True).stdout)


# 1. a silent short: the shape that crashed on 2026-12-14
build_fixture(3, silent=True)
r = run({"LONG": "0"})
ok(r.returncode == 0, f"assemble must succeed on a silent 3-scene fixture:\n{r.stderr[-1500:]}")
out = ROOT / "episode_final.mp4"
ok(out.exists() and out.stat().st_size > 50_000, "an mp4 must come out")
info = probe(out)
dur = float(info["format"]["duration"])
ok(4.0 < dur < 30.0, f"duration {dur:.1f}s is outside a sane short range")
ok(info["streams"][0]["width"] == 1080 and info["streams"][0]["height"] == 1920, info["streams"][0])

# 1b. the build records the motion the thumbnail reproduces (main 2026-12-19): one entry per
#     scene, shot 0 only, and the crossfade length, so the cover can be cut from the still at the
#     video's own crop when no caption-free frame exists
_ep = json.loads((ROOT / "episode.json").read_text())
ok(isinstance(_ep.get("scene_motion"), list) and len(_ep["scene_motion"]) == 3,
   f"scene_motion is not one entry per scene: {_ep.get('scene_motion')}")
ok(all(isinstance(m, dict) and m.get("z0") and m.get("frames") for m in _ep["scene_motion"]),
   f"a scene has no usable motion: {_ep['scene_motion']}")
ok(abs(float(_ep.get("scene_fade", 0)) - 0.3) < 0.01, f"scene_fade missing: {_ep.get('scene_fade')}")
ok(_ep["scene_motion"][0]["z1"] > _ep["scene_motion"][0]["z0"],
   "scene 1 should punch in, and the record says it does not")

# 2. the static check must be able to read the file this build produced
sys.path.insert(0, str(ROOT / "pipeline"))
import static_check  # noqa: E402
probs, runs, d = static_check.check(str(out))
ok(isinstance(probs, list) and d > 0, "the static check must run on the built file")
print("  static check on the smoke build:", probs or "clean")

# 3. the long slot's shape: only with --long, because a 3840x3840 render of four scenes takes
#    minutes. Run it before a change that touches the governor, the end card or hold pairs.
if "--long" in sys.argv:
    build_fixture(4, silent=False)
    r = run({"LONG": "1"})
    ok(r.returncode == 0, f"assemble must succeed on a narrated long fixture:\n{r.stderr[-1500:]}")
    out = ROOT / "episode_final.mp4"
    ok(out.exists(), "the long fixture must produce an mp4")
    dur = float(probe(out)["format"]["duration"])
    ok(30.0 < dur < 50.0, f"long fixture duration {dur:.1f}s is outside 30-50s")

print(f"{n} assertions pass")
print("  the assembly runs end to end and produces a playable mp4")
