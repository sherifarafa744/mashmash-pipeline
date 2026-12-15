"""Format mode per slot (Sherif 2026-12-05, mystery format after his reference reel).

Normal slots: silent mystery Short, 15-22 s, 5-6 scenes.
Long slot (LONG_HOURS_UTC, default 18Z = 20:00 Cairo): ~45 s, 12 shots. It costs about
twice the images of a normal slot, so only one slot a day runs it. LONG=1 forces it,
LONG=0 turns it off.
"""
import os

LONG_HOURS_UTC = (18,)


def is_long() -> bool:
    forced = os.environ.get("LONG")
    if forced in ("0", "1"):
        return forced == "1"
    pa = os.environ.get("PUBLISH_AT") or ""
    try:
        return int(pa[11:13]) in LONG_HOURS_UTC
    except Exception:
        return False


def is_speaking() -> bool:
    """The characters talk (two-voice dialogue): always on the long slot; on the other slots
    when config.json has "speak_all": true (turned on after the long slot's first dialogue worked)."""
    if is_long():
        return True
    if os.environ.get("SPEAK") in ("0", "1"):
        return os.environ["SPEAK"] == "1"
    try:
        import json, pathlib
        cfg = json.loads((pathlib.Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))
        return bool(cfg.get("speak_all"))
    except Exception:
        return False


def _log_rows():
    import json, pathlib
    rows = []
    try:
        for line in (pathlib.Path(__file__).resolve().parent.parent / "episode_log.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    except Exception:
        pass
    return rows


def last_long_row():
    for r in reversed(_log_rows()):
        if r.get("long"):
            return r
    return None


def long_part() -> int:
    """Long slot two-part mystery (Sherif 2026-12-05): 1 = new mystery ending on a cliffhanger,
    2 = continue and solve the last long episode's mystery. 0 on the other slots.

    main 2026-12-15: a sequel is only built on a Part 1 that actually shipped as a short. The
    18Z episode that night went out at 461 seconds - eleven times its format - and building a
    Part 2 on top of it would inherit a story nobody watched to the end. Anything over 90s is
    treated as no Part 1 at all, so the slot gets a fresh standalone instead."""
    if not is_long():
        return 0
    if os.environ.get("TWO_PART") == "0":
        return 0
    last = last_long_row()
    if not last or last.get("part_no") != 1 or not last.get("mystery"):
        return 1
    try:
        dur = float(last.get("duration_s") or 0)
    except Exception:
        dur = 0.0
    if dur > 90:
        print(f"no part 2: the last long episode shipped at {dur}s, not a short - "
              "this slot is a fresh standalone", flush=True)
        return 1
    return 2
