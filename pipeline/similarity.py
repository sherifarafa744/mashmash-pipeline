"""Pre-publish similarity gate (Sherif 2026-12-03: "a real gate, not a promise").

Compares the new episode against the last FIVE published episodes on five axes:
title structure, opening spoken line, first frame composition, art style, story type.

STOP the publish (exit 1) when:
  - more than one axis matches or near-matches, OR
  - the art style is identical to the immediately previous episode.
A stop is NOT a skipped slot: main.py parks the build at the manual gate and the
report (similarity_report.json, also printed) goes to the user for the decision.

Runs standalone too: python pipeline/similarity.py [episode.json]
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
STRIP = re.compile(r"[!،,.…:;\"'«»()\-–—|؟?]+")
STOPWORDS = {"basbusa", "the", "a", "an", "and", "with", "her", "his", "in", "on", "at",
             "of", "to", "cat", "orange", "ginger", "scarf", "blue", "scene", "shot"}


def title_sig(t: str):
    t = t or ""
    return (t.strip().startswith("بسبوسة"), ".." in t, "؟" in t or "?" in t, "!" in t)


def opener_shape(line: str) -> str:
    w = (line or "").split()
    if not w:
        return "?"
    if w[0] == "بسبوسة":
        return "action"
    if w[0] in ("حاسبي", "انقذي", "اهربي", "بصي", "شوفي", "خدي"):
        return "warning"
    return "loss"


def frame_words(prompt: str) -> set:
    return {STRIP.sub("", w.lower()) for w in (prompt or "").split()
            if len(w) > 3 and w.lower() not in STOPWORDS and STRIP.sub("", w)}


def load_last(n=5):
    rows = []
    try:
        for line in (ROOT / "episode_log.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    except Exception:
        pass
    return rows[-n:]


def main() -> None:
    ep = json.loads((ROOT / (sys.argv[1] if len(sys.argv) > 1 else "episode.json")).read_text())
    last = load_last()
    title = ep.get("title", "")
    opening = ep.get("opening_line") or ""
    frame = (ep.get("scenes") or [{}])[0].get("image_prompt", "")
    style = ep.get("art_style_idx")
    stype = ep.get("story_type", "")

    matched, detail = [], {}
    prev_rows = [r for r in last if r.get("arc") != ep.get("arc") or r.get("part") != ep.get("part")]
    for r in last:
        if r.get("title") and title_sig(r["title"]) == title_sig(title):
            matched.append("title structure")
            detail["title structure"] = f"same shape as '{r['title']}' (part {r.get('part')})"
            break
    for r in last:
        ol = r.get("opening_line") or ""
        if ol and (opener_shape(ol) == opener_shape(opening)
                   or " ".join(ol.split()[:2]) == " ".join(opening.split()[:2])):
            matched.append("opening spoken line")
            detail["opening spoken line"] = f"same shape/first words as '{ol}'"
            break
    for r in last:
        try:
            p = ROOT / "episodes" / (r.get("arc") or "") / f"ep{r.get('part')}.json"
            prev_frame = (json.loads(p.read_text()).get("scenes") or [{}])[0].get("image_prompt", "")
        except Exception:
            continue
        a, b = frame_words(frame), frame_words(prev_frame)
        if a and b and len(a & b) / max(1, len(a | b)) >= 0.45:
            matched.append("first frame composition")
            detail["first frame composition"] = f"scene 1 overlaps part {r.get('part')} ({len(a & b)} shared keywords)"
            break
    same_style_prev = bool(last) and style is not None and last[-1].get("art_style_idx") == style
    if same_style_prev:
        matched.append("art style (identical to previous episode)")
        detail["art style"] = f"style {style} = previous episode's style"
    else:
        for r in last:
            if style is not None and r.get("art_style_idx") == style:
                matched.append("art style")
                detail["art style"] = f"style {style} seen at part {r.get('part')}"
                break
    for r in last:
        if stype and r.get("story_type") == stype:
            matched.append("story type")
            detail["story type"] = f"'{stype}' same as part {r.get('part')}"
            break

    stop = same_style_prev or len(matched) > 1
    report = {"episode_title": title, "part": ep.get("part"), "stop": stop,
              "matched_axes": matched, "detail": detail,
              "compared_against": [{"part": r.get("part"), "title": r.get("title")} for r in last]}
    (ROOT / "similarity_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (ROOT / "similarity_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("SIMILARITY:", "STOP" if stop else "OK", "-", len(matched), "axis match(es):", matched)
    for k, v in detail.items():
        print(f"  {k}: {v}")
    if stop:
        print("publish stopped pending the user's decision (gate waits for go-/nogo- tag)")
        sys.exit(1)


if __name__ == "__main__":
    main()
