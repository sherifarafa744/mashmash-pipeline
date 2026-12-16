"""Every workflow file must parse, and every step must be well formed (main 2026-12-16).

On 2026-12-16 a pip install step was pasted between actions/setup-python@v5 and its own
`with:` block. The `with:` landed on a step that already had `run:`, GitHub rejected the whole
file with "unexpected with key" at line 116, and every run after it - including the evening
slot's dispatch - failed before a job started. Reading the YAML found nothing; parsing it finds
it in a second.

Run: python3 tests/test_workflows.py   (needs PyYAML, no network, no keys)
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"

try:
    import yaml
except Exception as e:  # pragma: no cover
    print(f"PyYAML is required for this check: {e}")
    sys.exit(1)

FAILS = []


def ok(cond, msg):
    if not cond:
        FAILS.append(msg)


files = sorted(WORKFLOWS.glob("*.yml"))
ok(bool(files), "no workflow files found - is this the repo root?")

for path in files:
    name = path.name
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as e:
        FAILS.append(f"{name}: does not parse ({e})")
        continue
    ok(isinstance(doc, dict), f"{name}: top level is not a mapping")
    if not isinstance(doc, dict):
        continue
    # PyYAML reads the bare key `on` as the boolean True.
    ok(("on" in doc) or (True in doc), f"{name}: no `on:` trigger block")
    jobs = doc.get("jobs")
    ok(isinstance(jobs, dict) and jobs, f"{name}: no jobs")
    for job_name, job in (jobs or {}).items():
        steps = (job or {}).get("steps")
        ok(isinstance(steps, list) and steps, f"{name}/{job_name}: no steps")
        for i, step in enumerate(steps or [], 1):
            where = f"{name}/{job_name} step {i}"
            ok(isinstance(step, dict), f"{where}: not a mapping")
            if not isinstance(step, dict):
                continue
            has_run, has_uses = "run" in step, "uses" in step
            ok(has_run or has_uses, f"{where}: has neither run nor uses")
            ok(not (has_run and has_uses), f"{where}: has both run and uses")
            ok(not (has_run and "with" in step),
               f"{where}: has both run and with - this is the 2026-12-16 breakage")
            label = step.get("name") or step.get("uses") or step.get("run", "")[:40]
            ok(isinstance(label, str), f"{where}: name/uses is not a string")

if FAILS:
    print(f"{len(FAILS)} workflow failures")
    for f in FAILS:
        print("  FAIL:", f)
    sys.exit(1)
print(f"workflows parse and every step is well formed ({len(files)} files)")
