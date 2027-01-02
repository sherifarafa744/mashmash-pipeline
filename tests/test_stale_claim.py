"""A claim left by a dead attempt must not block the slot (main 2027-01-02).

2027-01-01: attempt 2 claimed the 18Z slot, died inside main.py, and attempt 3 skipped with a
green run - "Build attempt already claimed" - so the slot published nothing. slot.claim now
releases a claim whose attempt is gone, and never touches one a live attempt may still hold.
"""
import json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import slot  # noqa: E402

SLOT = "2027-01-01T18:00:00.000Z"
_published = slot.slot_published
fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. a slot that already has its video keeps its claim
slot.slot_published = lambda p: True
slot.release_claim = lambda p: fails.append("released a claim on a published slot") or True
slot.other_run_in_flight = lambda: fails.append("asked about runs on a published slot")
ok(slot.heal_stale_claim(SLOT) is False, "a published slot's claim was healed")

# 2. a live attempt keeps its claim: another run is queued or running
released = []
slot.slot_published = lambda p: False
slot.other_run_in_flight = lambda: True
slot.release_claim = lambda p: released.append(p) or True
ok(slot.heal_stale_claim(SLOT) is False, "healed a claim while another run was in flight")
ok(released == [], "released a claim while another run was in flight")

# 3. an unreadable run list keeps its claim
slot.other_run_in_flight = lambda: None
ok(slot.heal_stale_claim(SLOT) is False, "healed a claim without being able to read the run list")
ok(released == [], "released a claim on an unreadable run list")

# 4. the dead attempt's claim is released
slot.other_run_in_flight = lambda: False
ok(slot.heal_stale_claim(SLOT) is True, "a dead attempt's claim was not released")
ok(released == [SLOT], f"released the wrong slot: {released}")

# 5. slot_published reads the episode log, and only for its own slot
old = os.getcwd()
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    with open("episode_log.jsonl", "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"publish_at": SLOT, "video_id": "x"}) + "\n")
        fh.write("not json\n")
    ok(_published(SLOT) is True, "a logged slot read as unpublished")
    ok(_published("2027-01-02T18:00:00.000Z") is False, "an unlogged slot read as published")
    os.chdir(old)
    ok(_published(SLOT) is False, "a missing episode log read as published")

if fails:
    print(f"{len(fails)} stale-claim assertion(s) failed")
    raise SystemExit(1)
print("stale claim: a dead attempt's claim is released, a live one is left alone")
