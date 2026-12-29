"""One forced rescue for a slot whose build failed after taking the claim (main 2026-12-28).

The 22 Dec slot died fourteen minutes into the build on a VOICE LENGTH STOP, the claim was already
taken, and nothing could build that slot again. The rescue is deliberately narrow: five conditions,
any doubt is a skip, and the marker tag makes it once-per-slot.
"""
import datetime as dt
import os
import sys
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import dispatch_slot as d  # noqa: E402
import rescue_slot as r  # noqa: E402
import slot  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


SLOT = "2026-12-29T09:00:00.000Z"
NOW = dt.datetime(2026, 12, 29, 5, 10, tzinfo=dt.timezone.utc)   # 3h50m before the slot
NEAR = dt.datetime(2026, 12, 29, 6, 0, tzinfo=dt.timezone.utc)   # 3h00m before the slot


def run(rid, status, conclusion, created="2026-12-29T05:01:00Z"):
    return {"id": rid, "status": status, "conclusion": conclusion, "created_at": created,
            "html_url": f"https://github.com/example/run/{rid}"}


def decide(now=NOW, claim=True, marker=False, logged=(), release=False, active=False,
           runs=None, list_error=None, slot_job=True, feed=None):
    """Drive decide() against a canned GitHub and a canned channel feed.

    feed: None = nothing published at the slot, True = an entry inside the window,
    "error" = the feed could not be read."""
    def api(path, method="GET", data=None):
        if list_error and path.startswith("/actions/workflows/"):
            raise list_error
        if path.startswith("/git/ref/"):
            ref = "refs/" + path[len("/git/ref/"):]
            if marker and "force-dispatched" in ref:
                return {"ref": ref}
            if claim and "slot-claim" in ref:
                return {"ref": ref}
            raise urllib.error.HTTPError(path, 404, "not found", None, None)
        if path.startswith("/releases/tags/"):
            if release:
                return {"tag_name": path.split("/")[-1]}
            raise urllib.error.HTTPError(path, 404, "not found", None, None)
        if path.startswith("/actions/workflows/daily.yml/runs"):
            rs = runs if runs is not None else [run(1, "completed", "failure")]
            if active:
                rs = [run(2, "in_progress", None, created="2026-12-29T05:05:00Z")] + list(rs)
            return {"workflow_runs": rs}
        if path.startswith("/actions/runs/"):
            return {"jobs": [{"name": f"episode {SLOT}"}] if slot_job else [{"name": "x"}]}
        raise AssertionError("unexpected API call " + path)

    d.api = api
    d.logged_slots = lambda: set(logged)
    d.say = lambda *a, **k: None
    d.DRY = True
    r.feed_published_near = lambda slot_: (None if feed == "error" else bool(feed))
    return r.decide(now, SLOT)


# 1. the 22 Dec case: claim taken, the run ended failure, nothing published, the slot is far
verdict, why = decide()
ok(verdict == "dispatch", f"a failed attempt was not rescued: {why}")

# 2. the marker stops the second rescue
verdict, why = decide(marker=True)
ok(verdict == "skip" and "rescue already ran" in why, f"the marker did not stop a second rescue: {why}")

# 3. the slot too close to build
verdict, why = decide(now=NEAR)
ok(verdict == "skip" and "3h10m" in why, f"a slot 3h away was rescued: {why}")

# 4. the run succeeded (published, or guard-skipped): never force
verdict, why = decide(runs=[run(1, "completed", "success")])
ok(verdict == "skip" and "not failure or cancelled" in why, f"a successful run was rescued: {why}")

# 5. no claim: that is the dispatcher's slot, not a rescue
verdict, why = decide(claim=False)
ok(verdict == "skip" and "dispatcher" in why, f"a slot with no claim was rescued: {why}")

# 6. it published: an episode-log row or a reel release both stop it
verdict, why = decide(logged=[SLOT])
ok(verdict == "skip" and "published" in why, f"a logged slot was rescued: {why}")
verdict, why = decide(release=True)
ok(verdict == "skip" and "release exists" in why, f"a released slot was rescued: {why}")

# 7. something is still running for it
verdict, why = decide(active=True)
ok(verdict == "skip" and "still queued or running" in why, f"an active run did not stop it: {why}")

# 8. a cancelled run counts the same as a failed one
verdict, why = decide(runs=[run(1, "completed", "cancelled")])
ok(verdict == "dispatch", f"a cancelled attempt was not rescued: {why}")

# 9. an unreadable list is a doubt, not a reason to force
verdict, why = decide(list_error=urllib.error.URLError("boom"))
ok(verdict == "skip", f"an unreadable run list forced a build: {why}")

# 10. no run carries this slot's job: nothing to rescue
verdict, why = decide(slot_job=False)
ok(verdict == "skip" and "no run carries" in why, f"a slot with no attempt was rescued: {why}")

# 11. the build side must honour force, or the rescue dispatches into a claim that refuses it
daily = open(os.path.join(ROOT, ".github", "workflows", "daily.yml"), encoding="utf-8").read()
ok('FORCE: ${{ github.event.inputs.force }}' in daily,
   "the claim step does not receive the force input")
ok('elif [ "$FORCED" = "1" ]' in daily,
   "the claim step has no forced branch, so a rescue would be refused by the claim")

# 11b. main 2026-12-28: force never works on its own. It counts only with the rescue marker, and
# every other value - empty, garbage, a hand dispatch that types force=1 - reads as 0.
ok('FORCED=0' in daily, "the claim step does not start with force off")
ok('python3 pipeline/slot.py rescue-marker "$PUBLISH_AT"' in daily,
   "the claim step does not check the rescue marker before honouring force")
ok('elif [ "$FORCE" = "1" ]' not in daily,
   "force still bypasses the claim without the rescue marker")
ok(slot.rescue_marker_ref(SLOT) == "refs/tags/force-dispatched-2026-12-29-0900Z",
   f"the marker ref format changed: {slot.rescue_marker_ref(SLOT)}")
ok(r.marker_ref(SLOT) == slot.rescue_marker_ref(SLOT),
   "the rescue and the build disagree about the marker ref")

# 12. the rescue workflow runs inside both build windows
rescue = open(os.path.join(ROOT, ".github", "workflows", "rescue-slot.yml"), encoding="utf-8").read()
ok("'10,15,20,25,35,45 5 * * *'" in rescue and "'10,15,20,25,35,45 14 * * *'" in rescue,
   "the rescue does not fire inside both build windows")
ok("actions: write" in rescue and "contents: write" in rescue,
   "the rescue workflow cannot dispatch or write its marker")

# 13. main 2026-12-29: a publication shows only in the channel feed - the log and the release are
# written after the upload, so a run that uploaded and then died would otherwise be rescued into a
# second video for the same slot.
verdict, why = decide(feed=True)
ok(verdict == "skip" and "feed already has a video" in why,
   f"a slot already published in the feed was rescued: {why}")
verdict, why = decide(feed="error")
ok(verdict == "skip" and "feed could not be read" in why,
   f"an unreadable feed forced a build: {why}")

# 14. the widened window: 3h10m, and fires late enough to use it
ok(r.FORCE_WINDOW_S == 3 * 3600 + 10 * 60, f"the force window changed: {r.FORCE_WINDOW_S}")
rescue = open(os.path.join(ROOT, ".github", "workflows", "rescue-slot.yml"), encoding="utf-8").read()
ok("'10,15,20,25,35,45 5 * * *'" in rescue and "'10,15,20,25,35,45 14 * * *'" in rescue,
   "the rescue does not fire late enough in the window to use the 3h10m rule")

if fails:
    print(f"{len(fails)} rescue assertion(s) failed")
    raise SystemExit(1)
print("rescue: one forced attempt for a failed-after-claim slot, and never a second")
