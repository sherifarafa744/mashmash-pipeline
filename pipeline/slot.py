"""Publish-slot math. Slots are 09 and 18 UTC (11:00 and 20:00 Africa/Cairo).
Sherif 2026-12-06: the 12Z and 15Z slots are retired (two slots a day, so the long 18Z
slot keeps the image quota it needs).
Episodes are built ahead of time and uploaded PRIVATE with a YouTube publishAt
equal to the next slot, so GitHub scheduler delays never move the publish time.

  python pipeline/slot.py target [ISO_NOW]   -> prints target ISO (UTC, Z)
  python pipeline/slot.py guard              -> prints "skip" if a successful run
                                                already served this target slot
Lead: build fires start 4h before a slot (05 and 14 UTC); a fire targets the first slot more than BUFFER away.
"""
import datetime as dt, json, os, sys, urllib.request

SLOT_HOURS = (9, 18)  # Sherif 2026-12-06: two slots a day (11:00 and 20:00 Cairo); 12Z/15Z retired to protect the image quota for the long slot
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
        want = target(now)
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

        # Sherif 2026-12-09: a slot another run is already building is not built twice. The
        # slot a run serves is target(its start time), so a queued fire is judged by when it
        # was created and a running one by when it actually started.
        for st in ("in_progress", "queued"):
            try:
                active = _runs(st)
            except Exception as e:
                print(f"guard: could not list {st} runs ({e}); continuing", file=sys.stderr)
                active = []
            for r in active:
                if r["id"] == me:
                    continue
                try:
                    if target(parse(r.get("run_started_at") or r["created_at"])) == want:
                        print(f"guard: run {r['id']} ({r.get('status')}) already claims slot {iso(want)}",
                              file=sys.stderr)
                        print("skip")
                        return
                except Exception:
                    pass

        try:
            runs = _runs("completed")
        except Exception as e:  # an API blip must not cost the slot; the log check still stands
            print(f"guard: could not list completed runs ({e}); continuing", file=sys.stderr)
            runs = []
        for r in runs:
            if r["conclusion"] == "success" and r.get("event") != "workflow_dispatch" and r["id"] != me and parse(r["created_at"]) >= parse(SINCE) and target(parse(r["created_at"])) == want:
                print("skip")
                return
        print("run")

if __name__ == "__main__":
    main()
