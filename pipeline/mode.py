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
