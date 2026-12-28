"""A schedule fire long past its own cron window skips itself (main 2026-12-28).

On 28 Dec the morning fire (15,30,45 4) arrived at 13:03Z. slot.resolve() took the hour from the
cron string, pinned the already-served 09Z slot, the guard skipped it in seven seconds, and the run
went green with no build - the 18Z slot had nothing until a hand dispatch at 13:40Z. A fire more
than an hour past the end of its window is now a loud skip, never a pin.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import slot  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


MORNING = "15,30,45 4 * * *"
EVENING = "15,30,45 13 * * *"

# 1. a fire inside its own window pins the slot it belongs to
ok(slot.resolve("2026-12-28T04:20:00Z", MORNING) == "2026-12-28T09:00:00.000Z",
   "a fire inside the morning window did not pin 09Z")
ok(slot.resolve("2026-12-28T13:20:00Z", EVENING) == "2026-12-28T18:00:00.000Z",
   "a fire inside the evening window did not pin 18Z")

# 2. ten minutes of lag is normal and still builds
ok(slot.resolve("2026-12-28T04:55:00Z", MORNING) == "2026-12-28T09:00:00.000Z",
   "a fire ten minutes late was not allowed to build")
ok(slot.resolve("2026-12-28T13:55:00Z", EVENING) == "2026-12-28T18:00:00.000Z",
   "a fire ten minutes late was not allowed to build the evening slot")

# 3. the 28 Dec case: eight hours late must not pin the already-served slot
try:
    got = slot.resolve("2026-12-28T13:03:00Z", MORNING)
    ok(False, f"an eight-hour-late fire still pinned {got}")
except slot.LateFire as e:
    ok("not pinning" in str(e), f"the late-fire message does not say what it did: {e}")

# 4. a late fire skips before any claim is read, so a claim can neither save nor double it
def _no_claim(*a, **k):
    raise AssertionError("resolve() read the claim on a late fire")


real_claim = slot.claim
slot.claim = _no_claim
try:
    slot.resolve("2026-12-28T13:03:00Z", MORNING)
    ok(False, "a late fire with a claim was not refused")
except slot.LateFire:
    pass
finally:
    slot.claim = real_claim

# 5. the pin job itself ends the run loudly and leaves the timestamps behind
with tempfile.TemporaryDirectory() as tmp:
    summary = os.path.join(tmp, "summary.md")
    env = dict(os.environ, RUN_CREATED_AT="2026-12-28T13:03:00Z", SCHEDULE_CRON=MORNING,
               GITHUB_STEP_SUMMARY=summary)
    env.pop("REQUESTED_SLOT", None)
    r = subprocess.run([sys.executable, os.path.join(HERE, "..", "pipeline", "slot.py"), "resolve"],
                       env=env, cwd=tmp, capture_output=True, text=True)
    ok(r.returncode == 3, f"a late fire did not stop the pin job (exit {r.returncode})")
    ok("LATE FIRE SKIPPED" in r.stdout, "the late fire left no line in the log")
    rec = {}
    try:
        rec = json.load(open(os.path.join(tmp, "late_fire_skipped.json"), encoding="utf-8"))
    except OSError as e:
        ok(False, f"no late_fire_skipped record: {e}")
    block = rec.get("late_fire_skipped") or {}
    ok(block.get("fire_time") == "2026-12-28T13:03:00.000Z",
       f"the record does not carry the fire time: {block.get('fire_time')}")
    ok(block.get("window_end") == "2026-12-28T04:45:00.000Z",
       f"the record does not carry the window end: {block.get('window_end')}")
    ok((block.get("late_by_seconds") or 0) > 8 * 3600,
       f"the record does not say how late the fire was: {block.get('late_by_seconds')}")
    ok(block.get("slot_it_would_have_used") == "2026-12-28T09:00:00.000Z",
       f"the record does not name the slot it refused: {block.get('slot_it_would_have_used')}")
    ok("late_fire_skipped" in open(summary, encoding="utf-8").read(),
       "the run summary does not carry the flag")

# 6. a fire that arrives before its own hour is still a plain mismatch, not a late fire
try:
    slot.resolve("2026-12-28T03:10:00Z", MORNING)
    ok(False, "a pre-window fire resolved to a slot")
except ValueError:
    pass

if fails:
    print(f"{len(fails)} late-fire assertion(s) failed")
    raise SystemExit(1)
print("late fire: an eight-hour-late fire skips loudly instead of pinning the old slot")
