"""Optional gate before upload (GATE=1): push a preview branch, wait for tag go-<run> or nogo-<run>.

HOW TO CHECK THIS GATE FROM OUTSIDE (learned the hard way, 2026-12-31).

The poll below runs 400 x 20s (about 2h13m) from the moment the preview is pushed, and when no
tag arrives it prints "no decision in time" and exits 1 - the build dies and the slot is lost.
So the reviewer has to see the preview inside that window, and the check for it must be one that
can actually say yes:

  GOOD:  GET /repos/{repo}/contents/preview?ref=preview-{run_id}      (lists scene*.png, thumb.jpg)
         GET /repos/{repo}/git/trees/preview-{run_id}?recursive=1     (same, whole branch)
  BAD:   GET /repos/{repo}/branches/preview-{run_id}
         raw.githubusercontent.com/.../preview-{run_id}/...
Both of the BAD ones answered "not found" on 2026-12-31 while the branch existed and held the
frames: raw.githubusercontent serves a cached copy, and the branches endpoint answered nothing
useful through the reader used for it. That day the 09Z build published its preview at about
07:14 Cairo, the reviewer's checks at 08:16 and 08:52 both said "absent", the gate gave up at
09:27, and the slot published nothing. A check that cannot confirm presence is not a check.
"""
import os, subprocess, sys, time, shutil, glob, pathlib
rid = os.environ["GITHUB_RUN_ID"]; repo = os.environ["GITHUB_REPOSITORY"]
def sh(c, check=True): return subprocess.run(c, shell=True, check=check, capture_output=True, text=True)
br = sh("git rev-parse --abbrev-ref HEAD").stdout.strip()
os.makedirs("/tmp/pv", exist_ok=True)
for f in ["episode_final.mp4", "episode.json", "thumb.jpg", "similarity_report.json"] + glob.glob("loopcheck/*.png") + glob.glob("scenes/scene*.png"):
    if os.path.exists(f): shutil.copy(f, "/tmp/pv/")
sh('git config user.name mashmash-bot; git config user.email bot@users.noreply.github.com')
sh(f"git checkout -q -b preview-{rid}")
os.makedirs("preview", exist_ok=True)
sh("cp /tmp/pv/* preview/ && git add -f preview && git commit -qm preview && git push -q origin HEAD")
sh(f"git checkout -q {br}")
print(f"preview ready on branch preview-{rid}; waiting for go-{rid} / nogo-{rid}", flush=True)
for _ in range(400):
    if sh(f"gh api repos/{repo}/git/ref/tags/go-{rid}", check=False).returncode == 0: print("GO"); sys.exit(0)
    if sh(f"gh api repos/{repo}/git/ref/tags/nogo-{rid}", check=False).returncode == 0: print("NOGO"); sys.exit(1)
    time.sleep(20)
print("no decision in time"); sys.exit(1)
