"""Every cron window must land inside the guard's 5-hour build lead (main 2026-12-22).

The first reverted morning shipped a schedule whose second window fired at 07:15-07:45Z for the
18:00Z slot. slot.py's guard refuses any run whose slot is more than 5h away - "a run this early
would be killed before its own upload" - so every one of those fires was skipped and the 18Z slot
had no build at all. This test reads the real workflow and the real slot list and fails when a
fire window cannot serve its slot.
"""
import os, re, sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import slot  # noqa: E402

LEAD_H = 5          # pipeline/slot.py refuses a run more than this far from its slot
MIN_MARGIN_H = 0.5  # and a run needs some time before the slot to build and upload

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


yml = open(os.path.join(ROOT, ".github/workflows/daily.yml"), encoding="utf-8").read()
crons = re.findall(r"-\s*cron:\s*'([^']+)'", yml)
ok(crons, "no cron line found in daily.yml")

hours = set()
for c in crons:
    minute, hour = c.split()[0], c.split()[1]
    for h in hour.split(","):
        hours.add(int(h))
    ok(all(0 <= int(m) < 60 for m in minute.split(",")), f"bad minute field: {c}")

for h in sorted(hours):
    lead = [(s - h) % 24 for s in slot.SLOT_HOURS]
    nearest = min(lead)
    ok(nearest <= LEAD_H,
       f"a fire at {h:02d}:xxZ targets the {((h + nearest) % 24):02d}Z slot, {nearest}h away, "
       f"beyond the {LEAD_H}h guard lead - every one of those fires is skipped")
    ok(nearest >= MIN_MARGIN_H or nearest == 0,
       f"a fire at {h:02d}:xxZ is only {nearest}h before its slot")

# and every slot must have at least one window that can actually serve it
for s in slot.SLOT_HOURS:
    serving = [h for h in hours if 0 < (s - h) % 24 <= LEAD_H]
    ok(serving, f"no cron window can serve the {s:02d}Z slot: every fire is beyond the "
                f"{LEAD_H}h lead, so that slot has no build")

if fails:
    print(f"{len(fails)} cron/lead assertion(s) failed")
    sys.exit(1)
print(f"cron lead: every window is inside the {LEAD_H}h guard lead, and every slot has one")
