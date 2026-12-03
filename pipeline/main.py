import subprocess, sys, pathlib, os
HERE = pathlib.Path(__file__).parent
STEPS = ["vote.py", "gen_script.py", "gen_voice.py", "gen_images.py", "assemble.py",
         "loop_check.py", "gen_thumbnail.py", "upload.py"]
if os.environ.get("STANDALONE") == "1":
    # Self-contained episode (Sherif 2026-12-03): no arc, no vote, no part number.
    STEPS = [("standalone.py" if s == "gen_script.py" else
              "gen_silence.py" if s == "gen_voice.py" else s) for s in STEPS if s != "vote.py"]
for step in STEPS:
    if step == "upload.py":
        # Pre-publish similarity gate (Sherif 2026-12-03): a stop is not a skipped
        # slot - park at the manual gate and let the user decide via go-/nogo- tag.
        sim = subprocess.run([sys.executable, str(HERE / "similarity.py")], check=False)
        # Character consistency (Sherif 2026-12-03): one Basbusa, scarf on her, no
        # second orange cat. A violation stops the publish the same way.
        chk = subprocess.run([sys.executable, str(HERE / "charcheck.py")], check=False)
        if sim.returncode != 0 or chk.returncode != 0 or os.environ.get("GATE") == "1":
            subprocess.run([sys.executable, str(HERE / "gate.py")], check=True)
    print("==", step, flush=True)
    subprocess.run([sys.executable, str(HERE / step)], check=True)
