"""Publish-slot math. Slots are 15 and 18 UTC (17:00 and 20:00 Africa/Cairo).
Sherif 2026-12-06: the 12Z and 15Z slots are retired (two slots a day, so the long 18Z
slot keeps the image quota it needs).
Episodes are built ahead of time and uploaded PRIVATE with a YouTube publishAt
equal to the next slot, so GitHub scheduler delays never move the publish time.

  python pipeline/slot.py target [ISO_NOW]   -> prints target ISO (UTC, Z)
  python pipeline/slot.py guard              -> prints "skip" if a successful run
                                                already served this target slot
Lead: build fires start ~4h30 before a slot (10 and 13 UTC); a fire targets the first slot more than BUFFER away.
"""
import datetime as dt, json, os, sys, urllib.request

# Sherif 2026-12-06: two slots a day, 11:00 and 20:00 Cairo; 12Z/15Z retired so the image
# quota goes to the long slot.
# ONE-WEEK TEST, Sherif 2026-12-14 ("انقل"): the short slot moves to 15 UTC / 17:00 Cairo for
# seven days, because the 09Z shorts drew 1, 4 and 0 views at 24h while the 18Z episodes drew
# 66-90, and the slot time was the least-examined variable. This is a test on his approval for
# that week, NOT a new standing choice: when the week ends it goes back to (9, 18) unless he
# says otherwise. Everything else stays fixed (same silent format, length and checks).
SLOT_HOURS = (15, 18)
BUFFER = 2 * 3600  # target = first slot more than 2h away; builds start ~4h ahead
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
    if cmd == "target":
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
        if os.environ.get("FORCE") == "1":
            print("run")
            return
        wf = os.environ.get("WORKFLOW_FILE", "daily.yml")
        me = int(os.environ["GITHUB_RUN_ID"])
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
        def _runs(status: str) -> list:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/workflows/{wf}/runs?status={status}&per_page=30",
                headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
            return json.load(urllib.request.urlopen(req, timeout=60)).get("workflow_runs", [])

        # Main 2026-12-09: only a run that has actually STARTED and is building this slot may
        # claim it. A queued fire must never displace the build that is running now, or the
        # run holding the slot skips itself and hands the slot to a fire that may never land.
        try:
            active = _runs("in_progress")
        except Exception as e:  # an API blip must not cost the slot; the log check still stands
            print(f"guard: could not list in_progress runs ({e}); continuing", file=sys.stderr)
            active = []
        for r in active:
            if r["id"] == me:
                continue
            started = r.get("run_started_at")
            if not started:  # not actually building anything yet
                continue
            try:
                if target(parse(started)) == want:
                    print(f"guard: run {r['id']} started {started} and is building slot {iso(want)}",
                          file=sys.stderr)
                    print("skip")
                    return
            except Exception:
                pass

        # No completed-run fallback on purpose (main, 2026-12-09): a guard-skipped run also
        # concludes success, so a successful run is not evidence that the slot was uploaded and
        # counting it would let one skip cascade into a second skip and lose the slot. The
        # episode_log row above is the evidence that a slot actually went out.
        print("run")

if __name__ == "__main__":
    main()
