"""Keep an overdue completed daily video in a GitHub draft release, not YouTube.

Only the next day's exact same-format slot can restore the bundle. This module
never publishes a draft, changes a YouTube video, or overwrites a saved bundle.
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

from slot import SLOT_HOURS, iso, parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX_BUNDLE = 256 * 1024 * 1024
ASSET = "carryover.zip"
REQUIRED = {"episode.json", "episode_final.mp4", "thumb.jpg"}
OPTIONAL = {"thumb16x9.jpg", "gate_flags.json", "story_check_report.json", "episode.ass"}
MANIFEST = "carryover_manifest.json"


def canonical(at):
    t = parse(at)
    if t.tzinfo is None:
        raise ValueError("slot needs a timezone")
    t = t.astimezone(dt.timezone.utc)
    if t.hour not in SLOT_HOURS or t.minute or t.second or t.microsecond:
        raise ValueError("not an exact daily slot")
    return t


def tomorrow(at):
    return iso(canonical(at) + dt.timedelta(days=1))


def key(at):
    return "carryover-" + canonical(at).strftime("%Y-%m-%d-%H%MZ")


def releases():
    repo = os.environ["GITHUB_REPOSITORY"]
    pages = subprocess.check_output(["gh", "api", "--paginate", "--slurp",
                                     f"/repos/{repo}/releases?per_page=100"], text=True)
    return [r for page in json.loads(pages) for r in page]


def draft_for(at):
    matches = [r for r in releases() if r.get("tag_name") == key(at)]
    if not matches:
        return None
    if len(matches) != 1 or matches[0].get("draft") is not True:
        raise RuntimeError("expected exactly one unpublished carryover draft")
    return matches[0]


def bundle_asset(release):
    matches = [a for a in release.get("assets", []) if a.get("name") == ASSET]
    if len(matches) != 1 or matches[0].get("state") != "uploaded":
        raise RuntimeError("carryover draft is missing its completed video bundle")
    asset = matches[0]
    if not 0 < int(asset["size"]) <= MAX_BUNDLE:
        raise RuntimeError("carryover bundle size outside the expected range")
    return asset


def pack(source, path, at):
    meta = {"from_slot": iso(canonical(at)), "to_slot": tomorrow(at)}
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as z:
        for name in sorted(REQUIRED | OPTIONAL):
            p = source / name
            if name in OPTIONAL and not p.exists():
                continue
            if not p.is_file() or p.stat().st_size == 0:
                raise RuntimeError(f"cannot save a missing or empty {name}")
            z.write(p, name)
        z.writestr(MANIFEST, json.dumps(meta))
    if path.stat().st_size > MAX_BUNDLE:
        raise RuntimeError("carryover bundle is too large")
    return meta


def unpack(path, destination, at):
    with zipfile.ZipFile(path, "r") as z:
        names = set(z.namelist())
        if len(names) != len(z.namelist()) or not (REQUIRED | {MANIFEST}) <= names:
            raise RuntimeError("missing or duplicate carryover file")
        if not names <= REQUIRED | OPTIONAL | {MANIFEST}:
            raise RuntimeError("unexpected carryover file")
        if sum(i.file_size for i in z.infolist()) > MAX_BUNDLE or z.getinfo(MANIFEST).file_size > 2048:
            raise RuntimeError("oversized carryover file")
        meta = json.loads(z.read(MANIFEST))
        expected = iso(canonical(at))
        if meta.get("to_slot") != expected or tomorrow(meta.get("from_slot") or "") != expected:
            raise RuntimeError("carryover bundle does not match this exact slot")
        episode = json.loads(z.read("episode.json"))
        is_long = canonical(at).hour == 18
        if not episode.get("celebration") and bool(episode.get("mystery_slot")) != is_long:
            raise RuntimeError("carryover episode format does not match the slot")
        # Fixed file names only; validate before the worktree sees any of the saved art.
        for name in sorted(names - {MANIFEST}):
            with z.open(name) as src, (destination / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)
    return meta


def save(at):
    target = tomorrow(at)
    if draft_for(target) is not None:
        raise RuntimeError("a carryover draft already exists for the target slot; not overwriting it")
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / ASSET
        meta = pack(ROOT, path, at)
        tag = key(target)
        subprocess.run(["gh", "release", "create", tag, str(path), "--draft", "--title", tag,
                        "--notes", f"Unpublished carryover for {target}; source slot {meta['from_slot']}.",
                        "--target", os.environ["GITHUB_SHA"]], check=True)
    draft = draft_for(target)
    if not draft:
        raise RuntimeError("draft creation could not be verified")
    bundle_asset(draft)
    print(f"DEFERRED_SLOT {meta['from_slot']} -> {target}; saved in unpublished draft: {draft['html_url']}", flush=True)


def restore(at):
    draft = draft_for(at)
    if not draft:
        return False
    asset = bundle_asset(draft)
    repo = os.environ["GITHUB_REPOSITORY"]
    with tempfile.TemporaryDirectory() as tmp:
        temp = pathlib.Path(tmp)
        archive = temp / ASSET
        with archive.open("wb") as out:
            subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                            f"/repos/{repo}/releases/assets/{int(asset['id'])}"], stdout=out, check=True)
        if archive.stat().st_size != int(asset["size"]):
            raise RuntimeError("carryover download did not match the recorded bundle size")
        unpacked = temp / "unpacked"
        unpacked.mkdir()
        meta = unpack(archive, unpacked, at)
        for p in unpacked.iterdir():
            shutil.copy2(p, ROOT / p.name)
    print(f"CARRYOVER_RESTORED {meta['from_slot']} -> {meta['to_slot']}; no fresh episode build", flush=True)
    return True


def mark_consumed(at):
    """Record this saved premise against the latest state, never restore stale counters."""
    episode = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    if episode.get("celebration"):
        return
    premise_id = episode.get("premise_id")
    path = ROOT / "premises.json"
    picked = None
    if premise_id and path.exists():
        pool = json.loads(path.read_text(encoding="utf-8"))
        picked = next((p for p in pool.get("premises", []) if p.get("id") == premise_id), None)
        if picked and not picked.get("used_at"):
            picked["used_at"] = at
            path.write_text(json.dumps(pool, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path = ROOT / os.environ.get("STORY_STATE", "story_state_standalone.json")
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    state["standalone_count"] = int(state.get("standalone_count", 0)) + 1
    for key_name, val in (("used_settings", episode.get("setting")),
                          ("used_dangers", (picked or {}).get("danger_kind")),
                          ("used_titles", episode.get("title"))):
        if val:
            state[key_name] = ((state.get(key_name) or []) + [val])[-10:]
    state["last_duration_s"] = episode.get("duration_s")
    state["last_story_type"] = episode.get("story_type")
    state["last_hook_style"] = episode.get("hook_style")
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def output_ready(ready):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(f"ready={'true' if ready else 'false'}\n")


def main():
    command, at = sys.argv[1], os.environ["PUBLISH_AT"]
    if command == "save":
        save(at)
    elif command == "check":
        draft = draft_for(at)
        if draft:
            bundle_asset(draft)
        output_ready(bool(draft))
    elif command == "restore":
        if not restore(at):
            raise RuntimeError("the verified carryover draft disappeared; no substitute build")
    elif command == "mark-consumed":
        mark_consumed(at)
    else:
        raise SystemExit("expected check, save, restore or mark-consumed")


if __name__ == "__main__":
    main()
