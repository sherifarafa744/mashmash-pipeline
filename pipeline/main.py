import subprocess, sys, pathlib, os
HERE = pathlib.Path(__file__).parent
STEPS = ["vote.py", "gen_script.py", "gen_voice.py", "gen_images.py", "assemble.py",
         "loop_check.py", "gen_thumbnail.py", "upload.py"]
if os.environ.get("STANDALONE") == "1":
    # Self-contained episode (Sherif 2026-12-03): no arc, no vote, no part number.
    STEPS = [("standalone.py" if s == "gen_script.py" else
              "gen_silence.py" if s == "gen_voice.py" else s) for s in STEPS if s != "vote.py"]
for step in STEPS:
    if step == "assemble.py" and os.environ.get("STANDALONE") == "1":
        # Story check (Sherif 2026-12-04): want, obstacle, turn, ending visible in the
        # frames. One rework (rewrite the scenes, redraw) on a fail; a second fail is left
        # in story_check_report.json and checklist.py parks the slot.
        sc = subprocess.run([sys.executable, str(HERE / "storycheck.py")], check=False)
        if sc.returncode != 0:
            print("== story rework (once)", flush=True)
            rw = subprocess.run([sys.executable, str(HERE / "standalone.py"), "rework"], check=False)
            if rw.returncode == 0:
                subprocess.run([sys.executable, str(HERE / "gen_images.py")], check=False)
                subprocess.run([sys.executable, str(HERE / "storycheck.py")], check=False)
    if step == "upload.py":
        # Pre-publish similarity gate (Sherif 2026-12-03): a stop is not a skipped
        # slot - park at the manual gate and let the user decide via go-/nogo- tag.
        sim = subprocess.run([sys.executable, str(HERE / "similarity.py")], check=False)
        # Character consistency (Sherif 2026-12-03): one Basbusa, scarf on her, no
        # second orange cat. A violation stops the publish the same way.
        chk = subprocess.run([sys.executable, str(HERE / "charcheck.py")], check=False)
        # Pre-publish checklist (playbook/PLAYBOOK.md): the agreed format rules, checked
        # on the built episode. A failure parks the slot exactly like a gate stop.
        cl = subprocess.run([sys.executable, str(HERE / "checklist.py")], check=False)
        if sim.returncode != 0 or chk.returncode != 0 or cl.returncode != 0 or os.environ.get("GATE") == "1":
            subprocess.run([sys.executable, str(HERE / "gate.py")], check=True)
    if step == "gen_thumbnail.py":
        # Report-only ffmpeg checks (black frames, silence, loudness, frozen video).
        # Never fails a build: the thresholds are guesses until they are tuned on real
        # episodes, so this only puts the numbers in the run log.
        subprocess.run(["bash", str(HERE / "checks.sh"), "episode_final.mp4"], check=False)
    print("==", step, flush=True)
    subprocess.run([sys.executable, str(HERE / step)], check=True)
