"""The dispatcher must never start a second run for a slot (main 2026-12-28).

A run that is still queued has no jobs yet, so a check that matches job names cannot see it. The
04:50Z dispatcher could then dispatch a second run for the same slot. Any daily-episode run
created in the last 90 minutes that is still queued or running now counts as an attempt.
"""
import datetime as dt
import os
import sys
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import dispatch_slot as d  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


SLOT = "2026-12-29T09:00:00.000Z"
# main 2026-12-29: the clock is frozen at the dispatcher's own moment (04:55Z, 4h05m before the
# 09Z slot) instead of read from the wall. A real clock made this file fail every evening, when
# the slot its fixtures name is in the past.
NOW = dt.datetime(2026, 12, 29, 4, 55, tzinfo=dt.timezone.utc)


def ago(**kw):
    return (NOW - dt.timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(status="completed", created=None, rid=1, conclusion="success"):
    return {"id": rid, "status": status, "conclusion": conclusion,
            "created_at": created or ago(hours=8),
            "html_url": f"https://github.com/example/run/{rid}"}


def case(runs, jobs=None, claim=False, logged=(), list_error=None, now=None):
    """Run main() against a canned GitHub and report whether it dispatched."""
    calls = []

    def api(path, method="GET", data=None):
        calls.append((method, path))
        if list_error and path.startswith("/actions/workflows/"):
            raise list_error
        if path.startswith("/git/ref/"):
            if claim:
                return {"ref": path.replace("/git/ref/", "refs/")}
            raise urllib.error.HTTPError(path, 404, "not found", None, None)
        if path.startswith("/actions/workflows/daily.yml/runs"):
            return {"workflow_runs": runs}
        if path.startswith("/actions/runs/"):
            return {"jobs": jobs or []}
        if path.endswith("/dispatches"):
            return {}
        raise AssertionError("unexpected API call " + path)

    d.api = api
    d.clock = lambda: (now or NOW)
    d.logged_slots = lambda: set(logged)
    d.say = lambda *a, **k: None
    d.DRY = False
    d.slot_for = lambda now: d.slot.parse(SLOT)
    os.environ["SLOT"] = SLOT
    d.main()
    return [c for c in calls if c[1].endswith("/dispatches")]


# 1. a run created ten minutes ago that is still queued (no jobs yet) blocks the dispatch
ok(case([run(status="queued", created=ago(minutes=10))], jobs=[]) == [],
   "a queued run with no jobs did not stop the dispatch")

# 2. nothing at all: the dispatcher dispatches
ok(len(case([run(status="completed", created=ago(hours=20))])) == 1,
   "a free slot was not dispatched")

# 3. an old finished run for another slot is not an attempt on this one
jobs = [{"name": "episode 2026-12-28T09:00:00.000Z"}]
ok(len(case([run(status="completed", created=ago(hours=8))], jobs=jobs)) == 1,
   "a finished run for another slot blocked this slot")

# 4. a run that is still building this slot blocks the dispatch (the job-name check)
jobs = [{"name": "episode 2026-12-29T09:00:00.000Z"}]
ok(case([run(status="in_progress", created=ago(minutes=5))], jobs=jobs) == [],
   "a run already building this slot did not stop the dispatch")

# 5. a claim tag blocks it
ok(case([run(status="completed", created=ago(hours=20))], claim=True) == [],
   "an existing claim did not stop the dispatch")

# 6. a logged slot blocks it
ok(case([run(status="completed", created=ago(hours=20))], logged=[SLOT]) == [],
   "an episode-log row did not stop the dispatch")

# 7. an unreadable run list skips instead of dispatching blind
ok(case([], list_error=urllib.error.URLError("boom")) == [],
   "an unreadable run list still dispatched")

# 8. a fire that arrives more than 5h before its slot must not dispatch: the guard would skip
# the run it starts, and a green run with every step skipped looks like a real attempt.
EARLY = dt.datetime(2026, 12, 29, 3, 20, tzinfo=dt.timezone.utc)  # 5h40m before the 09Z slot
ok(case([run(status="completed", created=ago(hours=20))], now=EARLY) == [],
   "a fire 5h40m before its slot still dispatched a run the guard could only skip")

# 9. the same slot at 4h05m of lead still dispatches (the window's normal fire)
ok(len(case([run(status="completed", created=ago(hours=20))])) == 1,
   "a 4h05m lead no longer dispatches")

# 10. a FAILED run that carries this slot's job is not an attempt: the slot still needs one.
# main 2027-01-01: two failed 18Z attempts blocked the T-2h net and the slot was left with no run.
jobs = [{"name": "episode 2026-12-29T09:00:00.000Z"}]
ok(len(case([run(status="completed", conclusion="failure", created=ago(hours=2))], jobs=jobs)) == 1,
   "a failed run carrying this slot blocked the dispatch")

# 11. a run that finished successfully for this slot still blocks it
ok(case([run(status="completed", conclusion="success", created=ago(hours=2))], jobs=jobs) == [],
   "a successful run for this slot did not block the dispatch")

if fails:
    print(f"{len(fails)} dispatcher assertion(s) failed")
    raise SystemExit(1)
print("dispatcher: a queued run, a building run, a claim, a log row or an unreadable list all skip")
