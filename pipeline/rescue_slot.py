"""One forced second attempt for a slot whose build died after it took the claim (main 2026-12-28).

On 22 Dec a slot was lost to a VOICE LENGTH STOP fourteen minutes into the build: the run had
already taken the durable claim, so every later attempt was refused and the slot published nothing.
This rescues exactly that case, and only that case. All five conditions must hold, and any
unreadable input counts as a doubt, which means skip:

  1. the slot's claim tag exists and no daily-episode run is active;
  2. the run carrying this slot's job ended failure or cancelled (not success, not still running);
  3. the episode log has no row for the slot and no reel release exists for it;
  4. the slot is still more than 3h30m away;
  5. no force-dispatched marker tag exists for the slot.

When they hold it dispatches once with force=1 and writes the marker tag in the same breath, so a
second rescue of the same slot can never happen. The marker is written before the dispatch and
removed again if the dispatch call fails.

  python pipeline/rescue_slot.py             # decide and act
  DRY_RUN=1 python pipeline/rescue_slot.py   # decide and print only
"""
import datetime as dt, os, re, sys, urllib.error, urllib.request

ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import slot  # noqa: E402
import dispatch_slot as d  # noqa: E402

# main 2026-12-28: a build needs about 3h58m, so a forced attempt only makes sense while the slot
# is still well away. main 2026-12-29 widened it to 3h10m: a late publish inside the +2h grace is
# better than an empty slot.
FORCE_WINDOW_S = 3 * 3600 + 10 * 60

# The channel's own feed. Everything else this script reads to decide "it did not publish" is
# bookkeeping written AFTER the upload - the episode log, the reel release - so a run that uploaded
# and then died before those steps looks unpublished here. The feed is the only source that shows
# the publication itself (main 2026-12-29).
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UCby61oMRMmqNycg5-PVAlIA"
FEED_WINDOW_S = 30 * 60


def marker_ref(publish_at: str) -> str:
    """The same ref the build reads back (slot.rescue_marker_ref) - one definition, one format."""
    return slot.rescue_marker_ref(publish_at)


def tag_exists(ref: str):
    """True/False for a tag ref, None when it could not be read."""
    try:
        return d.api("/git/ref/" + ref.removeprefix("refs/")).get("ref") == ref
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        d.say("tag unreadable:", ref, e)
        return None
    except Exception as e:
        d.say("tag unreadable:", ref, e)
        return None


def release_exists(publish_at: str):
    """True if the slot's reel release exists - the build got as far as publishing one."""
    t = slot.parse(publish_at).astimezone(dt.timezone.utc) - dt.timedelta(minutes=1)
    tag = "reel-" + t.strftime("%Y-%m-%d-%H%M")
    try:
        d.api("/releases/tags/" + tag)
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        d.say("release unreadable:", tag, e)
        return None
    except Exception as e:
        d.say("release unreadable:", tag, e)
        return None


def feed_published_near(publish_at: str):
    """True if the channel feed carries an entry published within 30 minutes of the slot.

    None when the feed cannot be read or carries a timestamp we cannot parse - a doubt, never a
    reason to force a second upload."""
    try:
        req = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            xml = r.read().decode("utf-8", "replace")
    except Exception as e:
        d.say("channel feed unreadable:", e)
        return None
    if "<entry>" not in xml:
        d.say("channel feed has no entries:", xml[:120])
        return None
    want = slot.parse(publish_at).timestamp()
    for stamp in re.findall(r"<published>(.*?)</published>", xml):
        try:
            when = dt.datetime.fromisoformat(stamp.strip().replace("Z", "+00:00")).timestamp()
        except Exception:
            d.say("channel feed carries an unreadable timestamp:", stamp)
            return None
        if abs(when - want) <= FEED_WINDOW_S:
            d.say("the feed has an entry published at", stamp.strip(), "- within 30 min of", publish_at)
            return True
    return False


def slot_runs(publish_at: str):
    """[(created_at, status, conclusion, id, html_url)] for runs whose job names this slot."""
    try:
        runs = d.api(f"/actions/workflows/{d.WORKFLOW}/runs?per_page=10").get("workflow_runs") or []
    except Exception as e:
        d.say("run list unreadable:", e)
        return None
    out = []
    name = f"episode {publish_at}"
    for r in runs:
        try:
            jobs = d.api(f"/actions/runs/{r['id']}/jobs?per_page=30").get("jobs") or []
        except Exception as e:
            d.say("jobs unreadable for run", r.get("id"), e)
            return None
        if any(j.get("name") == name for j in jobs):
            out.append((r.get("created_at"), (r.get("status") or ""), (r.get("conclusion") or ""),
                        r.get("id"), r.get("html_url")))
    return out


def decide(now: dt.datetime, publish_at: str):
    """("dispatch", reason) or ("skip", reason). Every doubt is a skip."""
    left = (slot.parse(publish_at) - now).total_seconds()
    if left <= FORCE_WINDOW_S:
        return "skip", f"the slot is {left / 3600:.1f}h away, inside the 3h10m a build needs"

    claimed = d.claim_exists(publish_at)
    if claimed is None:
        return "skip", "the claim tag could not be read"
    if not claimed:
        return "skip", "no claim tag - a slot that was never attempted is the dispatcher's job"

    marker = tag_exists(marker_ref(publish_at))
    if marker is None:
        return "skip", "the force-dispatched marker could not be read"
    if marker:
        return "skip", "a rescue already ran for this slot"

    logged = d.logged_slots()
    if logged is None:
        return "skip", "the episode log could not be read"
    if publish_at in logged:
        return "skip", "the episode log has a row for this slot - it published"

    rel = release_exists(publish_at)
    if rel is None:
        return "skip", "the reel release could not be read"
    if rel:
        return "skip", "the slot's reel release exists - it published"

    feed = feed_published_near(publish_at)
    if feed is None:
        return "skip", "the channel feed could not be read, so a publication cannot be ruled out"
    if feed:
        return "skip", "the channel feed already has a video published at this slot"

    active = d.recent_active_run(now)
    if active is None:
        return "skip", "the run list could not be read"
    if active:
        return "skip", "a daily-episode run created in the last 90 minutes is still queued or running"

    runs = slot_runs(publish_at)
    if runs is None:
        return "skip", "the slot's runs could not be read"
    if not runs:
        return "skip", "no run carries this slot's job"
    runs.sort(key=lambda r: r[0] or "")
    created, status, conclusion, rid, url = runs[-1]
    if status in d.ACTIVE_STATES:
        return "skip", f"run {rid} is still {status}"
    if conclusion not in ("failure", "cancelled"):
        return "skip", (f"the last run for this slot ended {conclusion or 'without a conclusion'}, "
                        f"not failure or cancelled")
    return "dispatch", f"run {rid} ended {conclusion} after taking the claim ({url})"


def main() -> None:
    now = dt.datetime.now(dt.timezone.utc)
    publish_at = (os.environ.get("SLOT") or "").strip() or slot.iso(d.slot_for(now))
    d.say(f"rescue: now {now.strftime('%Y-%m-%dT%H:%M:%SZ')} slot {publish_at} dry_run={d.DRY}")

    verdict, reason = decide(now, publish_at)
    if verdict == "skip":
        d.say("SKIP:", reason)
        return
    d.say("RESCUE:", reason)
    if d.DRY:
        d.say("WOULD FORCE-DISPATCH", publish_at)
        return

    sha = (os.environ.get("GITHUB_SHA") or "").strip()
    if not sha:
        d.say("SKIP: no GITHUB_SHA to hang the marker tag on")
        return
    ref = marker_ref(publish_at)
    try:
        d.api("/git/refs", "POST", {"ref": ref, "sha": sha})
        d.say("marker written:", ref)
    except urllib.error.HTTPError as e:
        if e.code == 422:  # already exists: someone else got here first
            d.say("SKIP: the marker already exists")
            return
        raise
    try:
        d.api(f"/actions/workflows/{d.WORKFLOW}/dispatches", "POST",
              {"ref": "main", "inputs": {"publish_at": publish_at, "upload_mode": "direct",
                                         "force": "1"}})
    except Exception:
        try:  # the marker must not outlive a dispatch that never happened
            d.api("/git/refs/" + ref.removeprefix("refs/"), "DELETE")
            d.say("marker removed after a failed dispatch")
        except Exception as e:
            d.say("marker could not be removed:", e)
        raise
    d.say("FORCE-DISPATCHED", publish_at)


if __name__ == "__main__":
    main()
