"""A provider outage must not cost a slot (main 2026-12-15).

On 2026-12-15 two 18Z builds died seven minutes in because every Gemini model returned 503 and
the script step gave up after a five-minute fast pass, while the build had two hours of lead.
This checks that the fast pass still runs first, and that when every model is down the step
falls through to the deadline-based wait in pipeline/retry.py instead of raising.

Run: python3 tests/test_script_outage.py   (no network, no keys)
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

os.environ.setdefault("GEMINI_API_KEY", "test")
os.environ.setdefault("CF_ACCOUNT_ID", "test")
os.environ.setdefault("CF_API_TOKEN", "test")

import standalone  # noqa: E402
import retry  # noqa: E402

FAILS = []


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)


# 1. the wiring: the fast pass falls through to the outage wait instead of raising
src = (ROOT / "pipeline" / "standalone.py").read_text(encoding="utf-8")
ok("return _outage_wait(body)" in src,
   "the script step still gives up after the fast pass instead of waiting out the outage")
ok("SCRIPT_RESERVE_S" in src and "SCRIPT_CAP_S" in src,
   "the outage wait does not expose its reserve and cap")

# 2. _one_round walks every model and raises when all are down
class Boom(Exception):
    pass


calls = {"n": 0}


def boom(*a, **k):
    calls["n"] += 1
    raise Boom("HTTP Error 503: Service Unavailable")


real_urlopen, real_sleep, real_models = standalone.urllib.request.urlopen, standalone.time.sleep, standalone.MODELS
try:
    standalone.urllib.request.urlopen = boom
    standalone.time.sleep = lambda s: None
    standalone.MODELS = ["m1", "m2", "m3"]
    try:
        standalone._one_round(b"{}")
        ok(False, "_one_round did not raise when every model was down")
    except RuntimeError as e:
        ok("503" in str(e), f"_one_round raised without the provider reason: {e}")
    ok(calls["n"] == 3, f"_one_round tried {calls['n']} models, not all three")
finally:
    standalone.urllib.request.urlopen = real_urlopen
    standalone.time.sleep = real_sleep
    standalone.MODELS = real_models

# 3. _outage_wait goes through retry.call with the documented policy
seen = {}


def fake_call(fn, label, reserve_s=0, cap_s=0, spacing_s=0):
    seen.update({"label": label, "reserve": reserve_s, "cap": cap_s, "spacing": spacing_s,
                 "fn": fn})
    return "TXT"


real_call = retry.call
try:
    retry.call = fake_call
    out = standalone._outage_wait(b"{}")
finally:
    retry.call = real_call
ok(out == "TXT", "the outage wait did not return the retried answer")
ok(seen.get("reserve", 0) >= 1800,
   f"the outage wait reserves only {seen.get('reserve')}s before the slot; the rest of the build needs more")
ok(seen.get("spacing", 0) >= 60, "the outage wait retries without any spacing")
ok(seen.get("cap", 0) > seen.get("reserve", 0), "the outage cap is not longer than its reserve")

# 4. retry.call really holds at the deadline rather than looping for ever
real_deadline = retry.deadline
try:
    retry.deadline = lambda reserve_s, cap_s: 0  # already past
    try:
        retry.call(lambda: (_ for _ in ()).throw(Boom("503")), "script", reserve_s=60,
                   cap_s=120, spacing_s=1)
        ok(False, "retry.call did not hold at the deadline")
    except retry.Hold:
        pass
finally:
    retry.deadline = real_deadline

if FAILS:
    print(f"{len(FAILS)} outage-retry failures")
    for f in FAILS:
        print("  FAIL:", f)
    sys.exit(1)
print("outage retry holds: fast pass first, then the deadline-based wait")
