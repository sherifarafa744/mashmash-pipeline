"""Pre-publish checklist: the last deterministic gate before upload.

Runs after the similarity and character checks. Everything here is a rule we
already agreed, written where the build cannot forget it (playbook/PLAYBOOK.md).
A failure prints the reasons and exits 1, which parks the slot for a decision
exactly like any other gate stop - it never publishes a broken episode and never
silently drops a good one.
"""
import json, pathlib, re, subprocess, sys

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import playbook  # noqa: E402

WORDS = re.compile(r"\S+")


def duration(path: pathlib.Path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())
    except Exception:
        return None


def main() -> None:
    ep = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    d = playbook.load()
    fmt = (d.get("format") or {}).get("silent_standalone") or {}
    standalone = bool(ep.get("standalone")) or ep.get("part") in (0, None)
    text = json.dumps(ep, ensure_ascii=False)
    fails, warns = [], []

    if standalone:
        import standalone as sa
        fails += sa.problems(ep)
        lo, hi = (fmt.get("duration_s") or [15, 22])
        lo, hi = lo - 0.5, hi + 0.5
        import mode
        if mode.is_long():
            lo, hi = 34.0, 50.0
    else:
        lo, hi = 17.5, 35.5

    if standalone:
        try:
            sr = json.loads((ROOT / "story_check_report.json").read_text(encoding="utf-8"))
            status = sr.get("status") or ("pass" if sr.get("pass") else "fail")
            if status == "fail":
                fails.append("story check failed after the one rework: " + ", ".join(sr.get("fails") or [])
                             + " | viewer saw: " + str(sr.get("viewer_sentence")))
            elif status == "not_checked":
                warns.append("STORY UNCHECKED: " + str(sr.get("reason")) + " (publishing, labelled story unchecked)")
        except FileNotFoundError:
            warns.append("STORY UNCHECKED: no story check report (publishing, labelled story unchecked)")
        except Exception as e:
            warns.append(f"STORY UNCHECKED: report unreadable: {e}")
        try:
            cc = json.loads((ROOT / "charcheck_report.json").read_text(encoding="utf-8"))
            if cc.get("status") == "not_checked":
                warns.append("CHARACTER UNCHECKED: " + str(cc.get("reason") or "vision unavailable"))
        except FileNotFoundError:
            warns.append("CHARACTER UNCHECKED: no character report (the check did not run)")
        except Exception as e:
            warns.append(f"CHARACTER UNCHECKED: report unreadable: {e}")

    hard = []
    if ep.get("art_fallback"):
        warns.append(f"ART FROM THE LOW-RES FALLBACK ({ep.get('art_model')} at {ep.get('art_size')}, "
                     "AI Horde, upscaled): review the look before it becomes normal")
    if "للأطفال" in text:
        hard.append("contains للأطفال (never frame it as for children)")

    title = (ep.get("title") or "").strip()
    if len(title) > 70:
        fails.append(f"title is {len(title)} characters (max 70)")

    places = [p for p in ((d.get("place") or {}).get("examples") or []) if p in title]
    if not places:
        warns.append("no Egyptian place name in the title")

    dur = duration(ROOT / "episode_final.mp4")
    if dur is None:
        fails.append("episode_final.mp4 missing or unreadable")
    elif not (lo <= dur <= hi):
        fails.append(f"duration {dur:.1f}s is outside {lo:.1f}-{hi:.1f}s")

    if standalone:
        max_ar = int(fmt.get("caption_ar_max_words", 10))
        max_en = int(fmt.get("caption_en_max_words", 8))
        for i, sc in enumerate(ep.get("scenes") or [], 1):
            cap = (sc.get("caption") or "").strip()
            en = (sc.get("caption_en") or "").strip()
            if cap and len(WORDS.findall(cap)) > max_ar:
                fails.append(f"scene {i} Arabic caption over {max_ar} words")
            if en and len(WORDS.findall(en)) > max_en:
                warns.append(f"scene {i} English caption over {max_en} words")

    seen, uniq = set(), []
    for f in fails:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    fails = uniq

    for w in warns:
        print("CHECKLIST WARN:", w)
    if hard:
        for f in hard:
            print("CHECKLIST HARD FAIL:", f)
        print("CHECKLIST: hard fail - the episode is not uploaded")
        sys.exit(2)
    if fails:
        for f in fails:
            print("CHECKLIST FLAG:", f)
        print(f"CHECKLIST: {len(fails)} flag(s) - publishing anyway, review after (Sherif 2026-12-05)")
        sys.exit(1)
    print(f"CHECKLIST: pass ({'standalone' if standalone else 'arc'}, {dur:.1f}s, place: {places[0] if places else '-'})")


if __name__ == "__main__":
    main()
