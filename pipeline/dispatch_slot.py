"""Dispatch a daily-episode build when GitHub's own cron did not fire (main 2026-12-28).

GitHub dropped the schedule trigger on 26 Dec and again on 28 Dec; both slots were saved by a
manual 05:00Z dispatch, which left 3h58m of lead against a ~3h58m build - any later start loses
the slot or forces the +2h draft rule. This runs at 04:50Z and 13:50Z, reads the slot's claim tag
and the episode log, and dispatches only when neither exists. It never builds anything itself and
never touches the build's logic: the dispatch is the same one a person makes by hand
(publish_at pinned to the exact slot, upload_mode=direct, no force, no gate).

Uncertainty always skips. An unreadable run list, a claim tag that cannot be read, or any run
already carrying this slot's job is a reason not to dispatch, never a reason to dispatch twice.

main 2026-12-30: the same 5h rule the guard applies, applied here before spending a run. GitHub
delivered the 13:50Z cron fires at 12:20:51Z and 12:34:12Z, so the dispatcher aimed at 18:00Z with
5h39m of lead and started a run the guard could only skip - green in 37 seconds with every step
skipped, which looks like a healthy attempt from outside. A fire that early now skips and lets a
later fire in the same window dispatch.

  python pipeline/dispatch_slot.py            # decide and dispatch (schedule path)
  DRY_RUN=1 python pipeline/dispatch_slot.py  # decide and print only
  SLOT=2026-12-28T09:00:00.000Z ...           # force the slot (dry-run testing)
"""
import datetime as dt, json, os, pathlib, sys, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import slot  # noqa: E402

API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
REPO = os.environ.get("GITHUB_REPOSITORY", "sherifarafa744/mashmash-pipeline")
TOKEN = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
DRY = os.environ.get("DRY_RUN", "1").strip().lower() not in ("0", "false", "no", "")
WORKFLOW = "daily.yml"
# main 2026-12-28: a run that is still queued has no jobs yet, so the job-name check cannot see it
# and the 04:50Z dispatcher could start a second run for the same slot. Any daily-episode run
# created in the last 90 minutes that is still queued or running counts as an attempt on the slot.
RECENT_RUN_WINDOW_S = 90 * 60
ACTIVE_STATES = ("queued", "in_progress", "waiting", "requested", "pending")


def say(*parts) -> None:
    print(*parts, flush=True)


def api(path: str, method: str = "GET", data=None):
    headers = {"Accept": "application/vnd.github+json", "Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request(
        f"{API}/repos/{REPO}{path}", method=method,
        data=json.dumps(data).encode() if data is not None else None, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode()
    return json.loads(body) if body.strip() else {}


def slot_for(now: dt.datetime) -> dt.datetime:
    """The slot this run is meant to save: 09Z before noon UTC, 18Z after it.

    Fixed by the clock, not by slot.target(): a late dispatcher must not silently aim at the
    following slot."""
    hour = 9 if now.hour < 12 else 18
    return now.replace(hour=hour, minute=0, second=0, microsecond=0)


def claim_exists(publish_at: str):
    """True/False from the durable claim tag, None when it could not be read."""
    ref = slot.claim_ref(publish_at).removeprefix("refs/")
    try:
        return api("/git/ref/" + ref).get("ref") == "refs/" + ref
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        say("claim tag unreadable:", e)
        return None
    except Exception as e:  # network, timeout
        say("claim tag unreadable:", e)
        return None


def logged_slots():
    out = set()
    try:
        text = (ROOT / "episode_log.jsonl").read_text(encoding="utf-8")
    except OSError as e:
        say("episode log unreadable:", e)
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get("publish_at"):
            out.add(str(row["publish_at"]))
    return out


def recent_active_run(now: dt.datetime):
    """True if a run created in the last 90 minutes is still queued or running, None if unreadable.

    This is the guard the job-name check cannot give: a queued run exists before its jobs do."""
    try:
        runs = api(f"/actions/workflows/{WORKFLOW}/runs?per_page=10").get("workflow_runs") or []
    except Exception as e:
        say("run list unreadable:", e)
        return None
    for r in runs:
        state = (r.get("status") or "").strip().lower()
        if state not in ACTIVE_STATES:
            continue
        try:
            created = slot.parse(r["created_at"])
        except Exception:
            say("run", r.get("id"), "has an unreadable created_at")
            return None
        age = (now - created).total_seconds()
        if age <= RECENT_RUN_WINDOW_S:
            say(f"run {r.get('id')} is {state} and {age / 60:.0f} min old - it may not have jobs yet:",
                r.get("html_url"))
            return True
    return False


def run_exists(publish_at: str):
    """True if a recent daily-episode run for this slot is live or finished successfully.

    main 2027-01-01: a FAILED attempt used to count as "the slot already has a run". The two 18Z
    attempts that day died inside main.py (a Gemini 503 wave), and the T-2h net still read their
    job name as an attempt on the slot and skipped - so the slot was left with no run at all. A
    failed attempt is not an attempt: only a queued/running run, or one that finished successfully,
    blocks a dispatch. Returns None when the state cannot be read."""
    try:
        runs = api(f"/actions/workflows/{WORKFLOW}/runs?per_page=6").get("workflow_runs") or []
    except Exception as e:
        say("run list unreadable:", e)
        return None
    name = f"episode {publish_at}"
    for r in runs:
        try:
            jobs = api(f"/actions/runs/{r['id']}/jobs?per_page=30").get("jobs") or []
        except Exception as e:
            say("jobs unreadable for run", r.get("id"), e)
            return None
        if not any(j.get("name") == name for j in jobs):
            continue
        state = (r.get("status") or "").strip().lower()
        conclusion = (r.get("conclusion") or "").strip().lower()
        if state == "completed" and conclusion not in ("", "success"):
            say("run", r.get("id"), "carries this slot but ended", conclusion or "unreadable",
                "- not counting it as an attempt:", r.get("html_url"))
            continue
        say("run", r.get("id"), "already works this slot:", state, conclusion, r.get("html_url"))
        return True
    return False


def clock() -> dt.datetime:
    """The dispatcher's clock, in one place so a test can freeze it (main 2026-12-29).

    The suite used to read the real clock, so it went red every evening: the 09Z slot its fixtures
    name is in the past after ~09:00Z and the guard refuses it, which looks exactly like a broken
    dispatcher."""
    return dt.datetime.now(dt.timezone.utc)


def main() -> None:
    now = clock()
    publish_at = (os.environ.get("SLOT") or "").strip() or slot.iso(slot_for(now))
    say(f"dispatcher: now {now.strftime('%Y-%m-%dT%H:%M:%SZ')} slot {publish_at} dry_run={DRY}")

    late = now - slot.parse(publish_at)
    if late > dt.timedelta(seconds=slot.DAILY_LATE_GRACE_S):
        say("SKIP: the slot is past its +2h grace; a build now could not publish it")
        return

    # main 2026-12-30: a run this early sleeps inside upload.py until the slot and is killed by
    # the job's time limit first, so slot.py's guard skips it - correctly, but invisibly. Refuse
    # to spend the run at all; the window's later fires will dispatch once the lead is usable.
    if -late > dt.timedelta(hours=5):
        say(f"SKIP: slot {publish_at} is {-late.total_seconds() / 3600:.1f}h away, more than the "
            f"5h build lead; a run now could only skip itself")
        return

    claimed = claim_exists(publish_at)
    if claimed is None:
        say("SKIP: the claim tag could not be read, so an attempt may exist")
        return
    if claimed:
        say("SKIP: slot claim tag exists")
        return

    logged = logged_slots()
    if logged is None:
        say("SKIP: the episode log could not be read")
        return
    if publish_at in logged:
        say("SKIP: the episode log already has this slot")
        return

    active = recent_active_run(now)
    if active is None:
        say("SKIP: the run list could not be read, so an attempt may exist")
        return
    if active:
        say("SKIP: a daily-episode run created in the last 90 minutes is still queued or running")
        return

    busy = run_exists(publish_at)
    if busy is None:
        say("SKIP: the run list could not be read, so an attempt may exist")
        return
    if busy:
        say("SKIP: a daily-episode run already carries this slot")
        return

    if DRY:
        say("WOULD DISPATCH: no claim, no log row, no run for this slot")
        return
    api(f"/actions/workflows/{WORKFLOW}/dispatches", "POST",
        {"ref": "main", "inputs": {"publish_at": publish_at, "upload_mode": "direct"}})
    say("DISPATCHED", publish_at, "to", WORKFLOW)


if __name__ == "__main__":
    main()
