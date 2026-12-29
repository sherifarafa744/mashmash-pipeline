"""A hand tool must not publish into a slot that already published (main 2026-12-29).

rebuild-gated and publish-now both run the same guard first. It refuses on an episode-log row for
the slot, on a channel-feed entry published within 30 minutes of it, on a requested id that is
already in the feed, and on any unreadable feed.
"""
import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import published_guard as g  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


FEED = [("nh2HAyhl5Zc", dt.datetime(2026, 12, 28, 18, 0, 3, tzinfo=dt.timezone.utc)),
        ("P-ImqR9AFBU", dt.datetime(2026, 12, 28, 9, 0, 12, tzinfo=dt.timezone.utc))]


def run(publish_at=None, ids=None, feed=None, logged=None):
    """Drive main() with a canned feed and log; return the SystemExit message ('' = it passed)."""
    os.environ.pop("PUBLISH_AT", None)
    os.environ.pop("VIDEO_IDS", None)
    if publish_at:
        os.environ["PUBLISH_AT"] = publish_at
    if ids:
        os.environ["VIDEO_IDS"] = ids
    g.feed_entries = lambda: (None if feed == "error" else (FEED if feed is None else feed))
    g.logged_slots = lambda: set(logged or ())
    try:
        g.main()
        return ""
    except SystemExit as e:
        return str(e)


# 1. the slot that published: a feed entry 3 seconds after it
msg = run(publish_at="2026-12-28T18:00:00.000Z")
ok("REFUSING" in msg and "feed has" in msg, f"a published slot was not refused: {msg}")

# 2. a slot with a log row
msg = run(publish_at="2026-12-28T18:00:00.000Z", logged=["2026-12-28T18:00:00.000Z"])
ok("REFUSING" in msg and "episode log" in msg, f"a logged slot was not refused: {msg}")

# 3. a free slot passes
msg = run(publish_at="2026-12-30T09:00:00.000Z")
ok(msg == "", f"a free slot was refused: {msg}")

# 4. an unreadable feed refuses in both modes
msg = run(publish_at="2026-12-30T09:00:00.000Z", feed="error")
ok("REFUSING" in msg and "feed could not be read" in msg, f"an unreadable feed passed: {msg}")
msg = run(ids="abc123", feed="error")
ok("REFUSING" in msg, f"an unreadable feed passed the id check: {msg}")

# 5. ids: one already public, one not
msg = run(ids="nh2HAyhl5Zc")
ok("REFUSING" in msg and "nh2HAyhl5Zc" in msg, f"a public id was not refused: {msg}")
msg = run(ids="brandnew1,brandnew2")
ok(msg == "", f"unpublished ids were refused: {msg}")

# 6. nothing to check is an error, not a silent pass
msg = run()
ok("neither PUBLISH_AT nor VIDEO_IDS" in msg, f"an empty run did not fail: {msg}")

# 7. both hand tools actually run the guard, as their first substantive step
rebuild = open(os.path.join(ROOT, ".github", "workflows", "rebuild.yml"), encoding="utf-8").read()
now = open(os.path.join(ROOT, ".github", "workflows", "publish_now.yml"), encoding="utf-8").read()
ok("python3 pipeline/published_guard.py" in rebuild, "rebuild-gated does not run the guard")
ok("PUBLISH_AT: 2026-11-27T18:00:00.000Z" in rebuild,
   "rebuild-gated does not pin the slot it guards")
ok("python3 pipeline/published_guard.py" in now, "publish-now does not run the guard")
ok(now.index("published_guard.py") < now.index("publish_now.py"),
   "publish-now runs the guard after it has already published")

if fails:
    print(f"{len(fails)} guard assertion(s) failed")
    raise SystemExit(1)
print("published guard: a hand tool stops on a slot or an id that is already live")
