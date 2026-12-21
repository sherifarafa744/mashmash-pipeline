"""Append one line per episode to episode_log.jsonl: opening type, length, publish hour."""
import json, os, pathlib, datetime as dt
ROOT = pathlib.Path(__file__).resolve().parent.parent
ep = json.loads((ROOT / "episode.json").read_text())


def _setting(e):
    """The premise's setting, so a later slot can tell whether the world was already used.

    main 2026-12-21: the premise id and setting were not logged at all, so the same-day check
    had nothing to compare and the 09Z and 18Z slots both built Rashid and the mirrors."""
    if e.get("setting"):
        return e["setting"]
    try:
        for p in json.loads((ROOT / "premises.json").read_text(encoding="utf-8")).get("premises") or []:
            if p.get("id") and p.get("id") == e.get("premise_id"):
                return p.get("setting") or ""
    except Exception:
        pass
    return ""
at = os.environ.get("PUBLISH_AT", "")
row = {"logged_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
       "arc": os.environ.get("ARC_DIR"), "part": ep.get("part"), "title": ep.get("title"),
       "opening_type": ep.get("hook_style"), "opening_line": ep.get("opening_line"),
       "opening_words": len((ep.get("opening_line") or "").split()),
       "duration_s": ep.get("duration_s"), "scenes": len(ep.get("scenes", [])),
       "story_type": ep.get("story_type"), "publish_at": at, "voice_s": ep.get("voice_s"), "voice_tempo": ep.get("voice_tempo"), "language_style": ep.get("language_style") or "v1_egyptian", "motion_style": ep.get("motion_style") or "v1_zoom", "sfx_at_s": ep.get("sfx_at_s"), "caption_style": ep.get("caption_style") or "v1_sentence", "voice_style": ep.get("voice_style") or "v1_flat", "voice_name": ep.get("voice_name") or "Charon", "upload_mode": os.environ.get("UPLOAD_MODE") or "scheduled",
       "publish_hour_utc": int(at[11:13]) if at else None,
       "publish_hour_cairo": (int(at[11:13]) + 2) % 24 if at else None,
       "premise_id": ep.get("premise_id"), "setting": _setting(ep),
       "hook_mode": ep.get("hook_mode", "default"), "build_tag": ep.get("build_tag"), "art_style_idx": ep.get("art_style_idx"), "title_en": ep.get("title_en"), "opening_sfx": ep.get("opening_sfx", False), "tight_cut": ep.get("tight_cut", False), "no_top_hook": ep.get("no_top_hook", False), "danger_first": bool(ep.get("danger_first")), "loop_end": ep.get("loop_end", False), "music_gap": ep.get("music_gap", False), "music": ep.get("music"), "loop_ok": ep.get("loop_ok"), "loop_ssim": ep.get("loop_ssim"), "loop_luma_diff": ep.get("loop_luma_diff"), "format_issues": ep.get("format_issues", [])}
if ep.get("standalone"):
    try:
        _sr = json.loads((ROOT / "story_check_report.json").read_text(encoding="utf-8"))
        row["story_check"] = _sr.get("status") or ("pass" if _sr.get("pass") else "fail")
        if row["story_check"] == "not_checked":
            row["story_unchecked"] = True
            row["story_check_reason"] = _sr.get("reason")
    except Exception:
        row["story_check"] = "not_checked"
        row["story_unchecked"] = True
        row["story_check_reason"] = "no report"
    if ep.get("reworked"):
        row["story_reworked"] = True
if ep.get("narrated") and ep.get("mystery_slot"):
    row["long"] = True
    row["part_no"] = ep.get("part_no")
    row["mystery"] = {"story_sentence_en": ep.get("story_sentence_en"), "want": ep.get("want"),
                      "problem": ep.get("problem"), "turn": ep.get("turn"), "clues": ep.get("clues"),
                      "open_end": ep.get("open_end"), "title": ep.get("title"), "premise_id": ep.get("premise_id"),
                      "beats_en": [sc.get("caption_en") for sc in ep.get("scenes") or []],
                      "image_cast": "Basbusa (orange cat, blue scarf) and Ghorab (black crow)"}
if ep.get("narrated"):
    row["speaking"] = True
if ep.get("art_source"):
    row["art_source"] = ep["art_source"]
if ep.get("art_fallback"):
    row["art_fallback"] = True
    row["art_model"] = ep.get("art_model")
    row["art_size"] = ep.get("art_size")
try:
    _gf = json.loads((ROOT / "gate_flags.json").read_text(encoding="utf-8")).get("flags") or []
    if _gf:
        row["gate_flags"] = _gf
except Exception:
    pass
with open(ROOT / "episode_log.jsonl", "a") as f:
    f.write(json.dumps(row, ensure_ascii=False) + "\n")
print("logged:", row)
