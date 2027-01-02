"""Publish-slot math. Slots are 9 and 18 UTC (11:00 and 20:00 Africa/Cairo).
Sherif 2026-12-06: the 12Z and 15Z slots are retired (two slots a day, so the long 18Z
slot keeps the image quota it needs).
Episodes are built ahead of time and uploaded PRIVATE with a YouTube publishAt
equal to the next slot, so GitHub scheduler delays never move the publish time.

  python pipeline/slot.py target [ISO_NOW]   -> prints target ISO (UTC, Z)
  python pipeline/slot.py guard              -> prints "skip" if a successful run
                                                already served this target slot
Lead: build fires start ~4h30 before a slot (4 and 16 UTC); a fire targets the first slot more than BUFFER away.
"""
import datetime as dt, json, os, pathlib, sys, time, urllib.request

# Sherif 2026-12-06: two slots a day, 11:00 and 20:00 Cairo; 12Z/15Z retired so the image
# quota goes to the long slot.
# The one-week test that moved the short slot to 15 UTC / 17:00 Cairo (Sherif 2026-12-14,
# "انقل") ran from Dec 14 and ended with the Dec 21 Short. It was a test on his approval for that
# week, not a new standing choice, so the short slot is back at 09 UTC / 11:00 Cairo from
# Dec 22 - main assigned the revert on 2026-12-20 so the 11:00 Short is not missed. Everything
# else is unchanged: same silent format, length and checks.
SLOT_HOURS = (9, 18)
SCHEDULE_SLOTS = {"15,30,45 4 * * *": 9, "15,30,45 13 * * *": 18}
DAILY_LATE_GRACE_S = 2 * 3600
BUFFER = 2 * 3600  # target = first slot more than 2h away; builds start ~4h ahead
# main 2026-12-28: a schedule fire that arrives long after its own cron window is not a build for
# the slot it nominally belonged to. On 28 Dec the morning fire (15,30,45 4) landed at 13:03Z, was
# pinned to the already-served 09Z slot, guard-skipped in 7 seconds and the run went green with no
# build - the 18Z slot had nothing until a hand dispatch. A fire more than an hour past the end of
# its window now skips itself, loudly, and leaves the slot to the dispatcher.
LATE_WINDOW_S = 3600


class LateFire(Exception):
    """A schedule fire that arrived long after the end of its own cron window."""
# Runs before the build-ahead switch served slots in the old way; ignore them.
PAUSE_UNTIL = "2026-11-28T23:00:00Z"
SINCE = "2026-11-25T23:11:00Z"

def target(now: dt.datetime) -> dt.datetime:
    earliest = now + dt.timedelta(seconds=BUFFER)
    for day in (0, 1):
        d = (earliest + dt.timedelta(days=day)).date()
        for h in SLOT_HOURS:
            t = dt.datetime(d.year, d.month, d.day, h, tzinfo=dt.timezone.utc)
            if t > earliest:
                return t
    raise SystemExit("no slot")

def iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")

def parse(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def resolve(created_at: str, schedule: str = "", override: str = "") -> str:
    """Pin the slot before the episode job waits on concurrency; never use its start time."""
    created = parse(created_at).astimezone(dt.timezone.utc)
    if override:
        intended = parse(override)
        if intended.tzinfo is None:
            raise ValueError("publish_at needs a timezone")
        intended = intended.astimezone(dt.timezone.utc)
        if intended.hour not in SLOT_HOURS or intended.minute or intended.second or intended.microsecond:
            raise ValueError("publish_at must name an exact normal slot")
        return iso(intended)
    if schedule:
        hour = SCHEDULE_SLOTS.get(schedule)
        if hour is None or created.hour < int(schedule.split()[1]):
            raise ValueError("scheduled run could not be matched to its nominal UTC slot")
        end = window_end(schedule, created)
        late = (created - end).total_seconds()
        if late > LATE_WINDOW_S:
            raise LateFire(
                f"fire at {iso(created)} is {late / 60:.0f} min past the end of its own cron "
                f"window ({iso(end)}); not pinning it to {hour:02d}:00Z")
        return iso(created.replace(hour=hour, minute=0, second=0, microsecond=0))
    return iso(target(created))


def window_end(schedule: str, created: dt.datetime) -> dt.datetime:
    """The last minute of the cron window this fire belongs to (same hour, same day)."""
    minutes = [int(m) for m in schedule.split()[0].split(",")]
    return created.replace(hour=int(schedule.split()[1]), minute=max(minutes),
                           second=0, microsecond=0)


def claim_ref(publish_at: str) -> str:
    """One durable attempt marker per slot, independent of the workflow result."""
    return "refs/tags/slot-claim-" + parse(publish_at).astimezone(dt.timezone.utc).strftime("%Y-%m-%d-%H%MZ")


def rescue_marker_ref(publish_at: str) -> str:
    """The marker the rescue workflow writes before it force-dispatches a failed slot.

    main 2026-12-28: force never works on its own. The build honours force=1 only when this tag
    exists for the exact slot, and only rescue_slot.py writes it, so a hand dispatch that types
    force=1 builds nothing."""
    return ("refs/tags/force-dispatched-"
            + parse(publish_at).astimezone(dt.timezone.utc).strftime("%Y-%m-%d-%H%MZ"))


def marker_exists(ref: str):
    """True (present), False (definitely absent) or None (could not read).

    main 2027-01-01: this used to answer False on ANY exception, so a failed read looked exactly
    like "the tag does not exist". That is how a check that could not read anything was trusted
    as an answer all day: every claim-tag read came back "not found", including tags that had
    certainly built and published. A read that cannot answer now says so, and the caller decides;
    nothing folds an unreadable result into an absence."""
    base = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "Accept": "application/vnd.github+json"}
    req = urllib.request.Request(
        f"{base}/repos/{os.environ['GITHUB_REPOSITORY']}/git/ref/" + ref.removeprefix("refs/"),
        headers=headers)
    from urllib.error import HTTPError
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res).get("ref") == ref
    except HTTPError as e:
        if e.code == 404:
            return False  # the API answered: the ref is not there
        print(f"marker read failed for {ref}: HTTP {e.code}", file=sys.stderr)
        return None
    except Exception as e:  # transport, timeout, unparseable body
        print(f"marker read failed for {ref}: {e}", file=sys.stderr)
        return None


CLAIM_RETRY_S = 30


def claim(publish_at: str, sha: str, heal: bool = True) -> bool:
    # Create, don't update. GitHub atomically refuses an existing ref even if a run
    # outside the normal concurrency path is racing. Leave the ref after failure.
    from urllib.error import HTTPError, URLError
    ref = claim_ref(publish_at)
    base = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    url = f"{base}/repos/{os.environ['GITHUB_REPOSITORY']}/git"
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "Accept": "application/vnd.github+json", "Content-Type": "application/json"}

    def post():
        req = urllib.request.Request(url + "/refs", data=json.dumps({"ref": ref, "sha": sha}).encode(),
                                     headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=30) as res:
            if res.status == 201:
                return True
            raise RuntimeError(f"unexpected ref creation status {res.status}")

    def retryable(err) -> bool:
        # 422 means the ref already exists: a definite answer, checked below, never retried.
        if isinstance(err, HTTPError):
            return err.code in (403, 429) or err.code >= 500
        return True  # a transport error or a timeout: the write may or may not have landed

    try:
        return post()
    except (HTTPError, URLError, TimeoutError) as err:
        first = err
    # main 2026-12-29: one retry, 30s later, before the claim counts as failed. The 09Z
    # attempt died on a single HTTP 403 from this endpoint at 05:34Z and cost the slot its
    # whole build. If the first request did land, the retry gets a 422 and the verification
    # below reads the ref and skips - still exactly one attempt.
    if retryable(first):
        time.sleep(CLAIM_RETRY_S)
        try:
            return post()
        except (HTTPError, URLError, TimeoutError):
            pass
    req = urllib.request.Request(url + "/ref/" + ref.removeprefix("refs/"), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            if json.load(res).get("ref") == ref:
                # The ref is definitely there. If the attempt that left it is gone, the claim is
                # not an answer: release it and claim again (once, never in a loop).
                if heal and heal_stale_claim(publish_at):
                    return claim(publish_at, sha, heal=False)
                return False
    except (HTTPError, URLError, TimeoutError):
        pass
    raise RuntimeError(f"slot claim unverified; not starting a build: {first}") from first


def slot_published(publish_at: str) -> bool:
    """Whether this slot already has its video in the episode log."""
    try:
        for line in open("episode_log.jsonl", encoding="utf-8").read().splitlines():
            try:
                if json.loads(line).get("publish_at") == iso(parse(publish_at)):
                    return True
            except Exception:
                pass
    except Exception:
        pass
    return False


def other_run_in_flight():
    """True when another workflow run for this repo is queued or running, False when none is,
    None when the answer could not be read. None is never folded into "none" (main 2027-01-01:
    a read that cannot answer is not an answer)."""
    base = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "Accept": "application/vnd.github+json"}
    me = os.environ.get("GITHUB_RUN_ID", "")
    for status in ("in_progress", "queued"):
        req = urllib.request.Request(
            f"{base}/repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs"
            f"?status={status}&per_page=50", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                for run in json.load(res).get("workflow_runs", []):
                    if str(run.get("id")) != me:
                        return True
        except Exception as e:
            print(f"in-flight read failed ({status}): {e}", file=sys.stderr)
            return None
    return False


def heal_stale_claim(publish_at: str) -> bool:
    """Release a claim left behind by an attempt that is no longer running (main 2027-01-02).

    2027-01-01: attempt 2 claimed the 18Z slot and died inside main.py; attempt 3 read that claim
    as "already claimed" and skipped with a green run, so the slot published nothing. A claim
    whose attempt is gone is not an answer. It is released only when the slot has no video and no
    other run is queued or running, so a live attempt is never raced, and an unreadable answer
    leaves it alone."""
    if slot_published(publish_at):
        print(f"claim for {publish_at} kept: the slot already has its video")
        return False
    inflight = other_run_in_flight()
    if inflight is not False:
        print("claim for " + publish_at + " kept: "
              + ("another run is in flight" if inflight else "could not read the run list"),
              file=sys.stderr)
        return False
    print(f"claim for {publish_at} is stale: nothing is running and the slot has no video; "
          f"releasing it", flush=True)
    print(f"::warning title=stale claim released::{publish_at} was claimed by an attempt that is "
          f"no longer running and published nothing; the claim is released for this attempt")
    return release_claim(publish_at)


def release_claim(publish_at: str) -> bool:
    """Delete this slot's claim tag. True when it is gone afterwards, False when it stayed.

    Only the run that holds the claim calls this, on failure, so a slot whose attempt died can be
    attempted again. A read that cannot answer leaves the claim in place: better a stuck slot than
    two builds racing for one slot."""
    from urllib.error import HTTPError
    ref = claim_ref(publish_at)
    base = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "Accept": "application/vnd.github+json"}
    req = urllib.request.Request(
        f"{base}/repos/{os.environ['GITHUB_REPOSITORY']}/git/refs/" + ref.removeprefix("refs/"),
        headers=headers, method="DELETE")
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status in (204, 200)
    except HTTPError as e:
        if e.code == 404:
            return True  # already gone
        print(f"claim release failed for {ref}: HTTP {e.code}", file=sys.stderr)
        return False
    except Exception as e:
        print(f"claim release failed for {ref}: {e}", file=sys.stderr)
        return False


def finale_for(cfg, arc, ep):
    """Last part of a storyline. Explicit config.finale wins; otherwise config.episodes_per_arc
    caps every arc at N parts (an arc already past the cap gets its next part as the finale)."""
    fin = (cfg.get("finale") or {}).get("arc" + arc)
    if fin:
        return fin
    cap = cfg.get("episodes_per_arc")
    if not cap:
        return None
    return cap if ep < cap else ep + 1

def main() -> None:
    cmd = sys.argv[1]
    if cmd == "resolve":
        created = os.environ["RUN_CREATED_AT"]
        schedule = os.environ.get("SCHEDULE_CRON", "")
        try:
            print(resolve(created, schedule, os.environ.get("REQUESTED_SLOT", "")))
        except LateFire as e:
            # The pin job is the only thing that runs, so the run ends here: loud on purpose,
            # because a green run with no build is what hid the 28 Dec miss.
            rec = {"late_fire_skipped": {
                "reason": str(e),
                "fire_time": iso(parse(created)),
                "window_end": iso(window_end(schedule, parse(created))),
                "slot_it_would_have_used": iso(parse(created).replace(
                    hour=SCHEDULE_SLOTS.get(schedule, 0), minute=0, second=0, microsecond=0)),
                "schedule": schedule,
                "late_by_seconds": int((parse(created) - window_end(schedule, parse(created)))
                                       .total_seconds()),
                "skipped_at": iso(dt.datetime.now(dt.timezone.utc)),
                "saved_by": "dispatch-slot.yml at 04:50Z / 13:50Z, or the recovery wake",
            }}
            pathlib.Path("late_fire_skipped.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
            print("LATE FIRE SKIPPED:", e, flush=True)
            print(json.dumps(rec["late_fire_skipped"], ensure_ascii=False), flush=True)
            summary = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary:
                try:
                    with open(summary, "a", encoding="utf-8") as fh:
                        fh.write("### late_fire_skipped\n\n```json\n"
                                 + json.dumps(rec["late_fire_skipped"], ensure_ascii=False,
                                              indent=2) + "\n```\n")
                except OSError:
                    pass
            print(f"::error title=late_fire_skipped::{e}")
            raise SystemExit(3)
    elif cmd == "rescue-marker":
        # main 2026-12-28: force counts only when the rescue's marker tag exists for this slot.
        # An unreadable answer is 0, so every other path builds with the claim as usual.
        ref = rescue_marker_ref(os.environ["PUBLISH_AT"])
        state = marker_exists(ref)
        if state is None:
            # An unreadable answer still builds with the claim as usual (no accidental force),
            # but it says so on the run instead of passing as a clean "no marker".
            print(f"::warning title=rescue marker unreadable::{ref} could not be read; "
                  f"force is off for this slot")
        print("1" if state is True else "0")
    elif cmd == "release-claim":
        # main 2027-01-02: a claim left by a dead attempt blocked every later attempt for that
        # slot (2027-01-01: attempt 2 claimed, died in main.py, attempt 3 skipped with a green
        # run). The run that claimed now releases its own claim when it fails.
        print("released" if release_claim(os.environ["PUBLISH_AT"]) else "kept")
    elif cmd == "claim":
        print("acquired" if claim(os.environ["PUBLISH_AT"], os.environ["GITHUB_SHA"]) else "exists")
    elif cmd == "target":
        now = parse(sys.argv[2]) if len(sys.argv) > 2 else dt.datetime.now(dt.timezone.utc)
        print(iso(target(now)))
    elif cmd == "arcfor":  # arcfor 2 -> 3 once the arc2 finale has run and arc3 is set up
        arc = sys.argv[2]
        try:
            cfg = json.load(open("config.json"))
            ep = json.load(open(f"story_state_arc{arc}.json")).get("episode", 0)
            fin = finale_for(cfg, arc, ep)
            nxt = cfg.get("successor", {}).get("arc" + arc)
            if fin and ep >= fin and nxt:
                arc = nxt
        except Exception:
            pass
        print(arc)
    elif cmd == "mode":  # which kind of episode a slot gets
        # Sherif 2026-12-04: the arc format is retired. Three arc episodes in a row
        # failed the same family of checks (repeated story type, caption collisions,
        # style and cast drift, openers over the cap, cliffhangers), so every slot is
        # now a self-contained silent standalone. The arc code below and in
        # gen_script.py stays for the record; nothing selects it any more.
        print("standalone")
    elif cmd == "guard":
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and dt.datetime.now(dt.timezone.utc) < parse(PAUSE_UNTIL):
            print("skip")  # scheduled builds paused until the Gemini/Cloudflare quotas reset (user decision)
            return
        arc = os.environ.get("ARC_NUM", "")
        try:  # a new storyline stays off until the user approves it (config arcN_approved)
            if not json.load(open("config.json")).get(f"arc{arc}_approved", True):
                print("skip")
                return
        except Exception:
            pass
        try:  # arc format retired 2026-12-04: a dispatch that asks for an arc builds nothing
            if arc not in ("", "standalone") and json.load(open("config.json")).get("arc_format_retired"):
                print("skip")
                return
        except Exception:
            pass
        try:  # a storyline whose finale already ran must not continue: its slots stay empty until a new story is set up
            cfg = json.load(open("config.json"))
            if arc != "standalone":  # standalone episodes are not a numbered arc
                ep = json.load(open(f"story_state_arc{arc}.json")).get("episode", 0)
                fin = finale_for(cfg, arc, ep)
                if fin and ep >= fin:
                    print("skip")
                    return
        except Exception:
            pass
        now = dt.datetime.now(dt.timezone.utc)
        # Main 2026-12-09: a dispatch carries its own publish_at. Judge the guard against the
        # slot the workflow will actually use instead of recomputing it from wall time, or a
        # dispatch that names a slot closer than the next computed one would skip itself.
        want = parse(os.environ["PUBLISH_AT"]) if os.environ.get("PUBLISH_AT") else target(now)
        # Sherif 2026-12-09: a run that starts more than five hours before its own slot sleeps
        # inside upload.py until the slot, and the job's time limit kills it before it can
        # upload. On 2026-12-09 a delayed 06:44Z fire started at 09:00Z, targeted 18:00Z, and
        # would have died at 15:00Z without publishing. Too early is a skip, not a build.
        lead = (want - now).total_seconds()
        can_publish_saved = os.environ.get("CARRY_READY") == "true" and lead >= -DAILY_LATE_GRACE_S
        if lead <= 0 and not can_publish_saved:
            print(f"guard: pinned slot {iso(want)} has passed; no late new build", file=sys.stderr)
            print("skip")
            return
        if lead > 5 * 3600:
            print(f"guard: slot {iso(want)} is {lead / 3600:.1f}h away, more than the 5h build "
                  f"lead; a run this early would be killed before its own upload", file=sys.stderr)
            print("skip")
            return
        try:  # a Flow episode already claims this slot: the standalone it displaces is dropped, never run later
            fp = json.load(open("flow_pending.json"))
            if (fp.get("slot") or "") == iso(want):
                print("skip")
                return
        except Exception:
            pass
        try:  # a slot already logged (e.g. by a manual dispatch) must not get a second video
            for line in open("episode_log.jsonl", encoding="utf-8").read().splitlines():
                try:
                    if json.loads(line).get("publish_at") == iso(want):
                        print("skip")
                        return
                except Exception:
                    pass
        except Exception:
            pass
        # Daily jobs are serialized by the pinned slot in daily.yml, then acquire a
        # durable atomic claim just before the expensive generation step.
        print("run")

if __name__ == "__main__":
    main()
