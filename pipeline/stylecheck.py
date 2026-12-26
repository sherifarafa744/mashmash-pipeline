"""One art style per episode, checked instead of assumed (main 2026-12-15).

The style is locked at the source: character.style_text(idx) is the only style sentence any
prompt may carry. This module is the check that the lock held. One Gemini vision call labels
every scene against a fixed taxonomy, the episode's style is the label most scenes share, and
every scene that disagrees is named in the log. Each outlier gets ONE redraw with the locked
descriptor, then the set is re-checked once. If it still disagrees, the episode publishes with
a style flag: continuity beats a perfect set, and the review needs the numbers.

An API outage never costs a slot: no rows means the check reports unavailable and moves on,
exactly like charcheck.
"""
import json
import re
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

ROOT = pathlib.Path(__file__).resolve().parent.parent

STYLES = ("flat_cartoon", "cel_3d", "painterly", "photoreal", "other")

PROMPT = """You check the art style of scene images from ONE cartoon episode before it is
published. Every image is supposed to be drawn in a single style. They are not always.

For EACH image, label the rendering style with exactly one of these words:
- flat_cartoon: flat 2D cartoon or vector illustration. Judge the CHARACTERS and the foreground
  objects, not the background: bold clean black outlines and large areas of one flat colour per
  shape are flat_cartoon even when the sky, the sea or a wall behind them carries a soft gradient
  or a glow. A children's picture book looks like this.
- cel_3d: the characters THEMSELVES are 3D models - smooth rounded volumes, glossy highlights on
  fur or skin, airbrushed shading, and no black outline. A Pixar or game character looks like this.
  main 2026-12-26: the first version of this rule said any gloss or gradient made an image cel_3d,
  and the 18Z long came back with all ten flat frames labelled cel_3d. If the characters carry bold
  black outlines, answer flat_cartoon even when they are softly shaded.
- painterly: painted or watercolour illustration, visible brush texture, soft edges.
- photoreal: a photograph or a photorealistic render - real fur, real light, real camera lens.
- other: none of the above, or the image is unreadable.

Judge only HOW it is drawn, never WHAT it shows: a wide shot and a close-up in the same style
get the same label.

Reply STRICT JSON only, one entry per image in the order given:
[{"scene": 1, "style": "flat_cartoon"}, ...]"""

MAX_REDRAW = 2
# main 2026-12-24: "أي مشهد خارج الأسلوب يتعاد رسمه مرتين قبل ما يعدي بفلاج". One redraw was not
# enough - the 09Z Short came back 3D in the opening and the end card after a single pass - so a
# scene outside the style is redrawn, re-read, and redrawn again before it publishes with a flag.
ATTEMPTS = 2

# main 2026-12-15: the first live build redrew two scenes with the locked descriptor verbatim and
# both came back reading cel_3d again. The reason is in the descriptor itself: every style in
# character.STYLES ends with "soft cel shading", and cel shading is what a 3D render looks like.
# Asking again with the same words cannot pull a scene flat, so the redraw says what NOT to draw.
REDRAW = ("Draw this as flat 2D cartoon art, the same look as the other scenes of this episode: "
          "thick clean black outlines, large areas of flat colour, no gradients, no 3D render, "
          "no volumetric shading, no soft studio lighting, no photorealism, no camera depth of field.")


def intended_label(style_idx: int):
    """The style word this episode is actually drawn with, read from its own descriptor.

    main 2026-12-17: the Aswan-style "clean" pass and today's four-way split both come back to
    the same hole - the check compared a set against its own majority. When the majority is the
    drift, that reference is wrong by construction: today the plurality was cel_3d while the
    episode was drawn flat, so the redraw pulled scenes toward flat and then measured them
    against nothing (ref was None, and nothing can pass a None reference)."""
    try:
        import character
        text = character.style_text(style_idx).lower()
    except Exception:
        return None
    # Every descriptor carries negatives ("no 3D render", "no photorealism"). Those name what the
    # style is NOT, so they are stripped before the words are matched: style 0 reads as flat
    # cartoon, not as cel_3d because it says "no 3D render".
    text = re.sub(r"\bno [^,]+", "", text)
    for needle, lab in (("watercolor", "painterly"), ("watercolour", "painterly"),
                        ("painted", "painterly"), ("brush", "painterly"),
                        ("photo", "photoreal"), ("cel ", "cel_3d"), ("3d", "cel_3d"),
                        ("flat", "flat_cartoon"), ("vector", "flat_cartoon"),
                        ("cartoon", "flat_cartoon"), ("children", "flat_cartoon")):
        if needle in text:
            return lab
    return None


def reference_for(ref, style_idx: int, counts=None):
    """(reference used for the redraw and the recheck, intended label, where it came from).

    main 2026-12-25: the majority must never outrank the episode's intended style. The 09Z Short
    was a watercolor episode (art_style_idx 1) whose frames came back {cel_3d: 3, flat: 2}: cel_3d
    was the majority, so it became the reference, the three 3D frames were "the rest" and were
    never looked at, and the episode published mixed. 3D passed by being the drift.

    - every scene reads one label: that label is the reference (a unanimous set is the look the
      episode has, and there is no outlier to repair).
    - the set disagrees: the intended label decides which look is the right one.
    - the descriptor names nothing: the majority, or nothing at all."""
    want = intended_label(style_idx)
    unanimous = bool(counts) and len(counts) == 1
    # main 2026-12-26: a set that is 3D from end to end is still wrong in an episode that is not
    # drawn in 3D, so cel_3d is never its own reference. The 18Z long shipped ten cel_3d labels
    # and no style flag, because a unanimous set blessed its own drift.
    if want and want != "cel_3d" and ref == "cel_3d":
        return want, want, "the episode's intended style (a 3D set is never its own reference)"
    if unanimous and ref:
        return ref, want, "the set's own majority (every scene reads it)"
    if want:
        return want, want, "the episode's intended style"
    if ref:
        return ref, want, "the set's own majority"
    return None, None, "no reference"


def three_d(labels: dict) -> list:
    """The scenes the vision call read as a 3D render (main 2026-12-25): named, never "an outlier"."""
    return sorted(sn for sn, lab in labels.items() if lab == "cel_3d")


def redraw_text(style_idx: int, ref_used):
    """The words sent with a redraw. Flat cartoon keeps the wording that was proven in a build;
    any other intended style is described by its own descriptor, with the 3D and photographic
    failure modes still named - that negative list is why the flat wording worked."""
    if ref_used in (None, "flat_cartoon"):
        return REDRAW
    try:
        import character
        own = character.style_text(style_idx).strip().rstrip(".")
    except Exception:
        return REDRAW
    return ("Draw this in the episode's own style, the same look as the other scenes: " + own +
            ", no 3D render, no volumetric shading, no photorealism, no camera depth of field.")


def still_off(labels2: dict, redraw: list, ref_used) -> list:
    """Scenes that did not come back in the reference style. Without a reference there is
    nothing to fail, so this returns [] and the caller says so in the log."""
    if not ref_used:
        return []
    return [sn for sn in redraw if labels2.get(sn) not in (None, ref_used)]


def _redraw_until(ep, style_idx, want, sn, extra, merged, attempts=None) -> str:
    """Redraw one scene up to ATTEMPTS times, re-reading its style after each draw.

    "ok" when it comes back in the reference style, "off" when it does not after every attempt,
    "quota" when the day's image budget ran out mid-repair. `merged` collects the labels so the
    caller records the art that actually ships.
    """
    import gen_images
    for attempt in range(1, ATTEMPTS + 1):
        if attempts is not None:  # the count survives in episode.json after the log is truncated
            attempts[sn] = attempt
        try:
            gen_images.gen_one(sn, ep["scenes"][sn - 1], style_idx, extra)
        except gen_images.QuotaOut:
            print("style redraw skipped (image quota out): keeping the images we have", flush=True)
            return "quota"
        except (SystemExit, Exception) as e:
            print(f"style redraw of scene {sn} failed: {e}", flush=True)
            return "off"
        path = ROOT / "scenes" / f"scene{sn}.png"
        if not path.exists():
            print(f"style redraw of scene {sn} left no image", flush=True)
            return "off"
        lab = _labels(_rows([(sn, path)]) or []).get(sn)
        if lab:
            merged[sn] = lab
        print(f"style redraw of scene {sn} (attempt {attempt} of {ATTEMPTS}): "
              f"reads {lab or 'unreadable'}", flush=True)
        if lab in (None, want):
            if lab == want:
                again = _confirm(sn, want)
                if again and again != want:
                    merged[sn] = again
                    print(f"style redraw of scene {sn}: reads {want} once, {again} on a second "
                          "look - not passing it", flush=True)
                    continue
            return "ok"
    return "off"


def _parse(text):
    s = (text or "").strip()
    s = s[s.find("["): s.rfind("]") + 1]
    return json.loads(s)


def _rows(imgs):
    """Label every image. None when the vision call could not answer."""
    import base64
    import charcheck
    parts = [{"text": PROMPT}]
    for n, p in imgs:
        parts.append({"text": f"scene {n}:"})
        parts.append({"inline_data": {"mime_type": "image/png",
                                      "data": base64.b64encode(p.read_bytes()).decode()}})
    for model in charcheck.MODELS:
        for _attempt in range(2):
            try:
                rows = _parse(charcheck.ask(model, parts))
                print("style check model:", model, flush=True)
                return rows
            except Exception as e:
                print(f"{model} failed: {e}", flush=True)
    return None


def _labels(rows):
    out = {}
    for r in rows or []:
        try:
            sn = int(r.get("scene"))
        except Exception:
            continue
        lab = str(r.get("style") or "").strip().lower()
        if lab in STYLES:
            out[sn] = lab
    return out


def _confirm(sn: int, want):
    """A second, independent read of one frame (main 2026-12-25).

    The 18Z long's end card came back from a redraw labelled flat_cartoon and published as a 3D
    render: one read passed it. A frame that comes back in the wanted style after a redraw is read
    again, and only two reads that agree let it pass."""
    path = ROOT / "scenes" / f"scene{sn}.png"
    if not path.exists():
        return None
    return _labels(_rows([(sn, path)]) or []).get(sn)


def verdict(labels: dict, shots: dict):
    """(reference style, counts, outlier scene numbers).

    The reference is the label the most scenes share. A tie, or a reference held by fewer than
    half the scenes, is reported as no dominant style - that is what a five-style episode looks
    like from the inside, and the counts say so in the log."""
    counts = {}
    for sn, lab in labels.items():
        counts[lab] = counts.get(lab, 0) + 1
    if not counts:
        return None, counts, []
    ref = max(counts, key=lambda k: (counts[k], -STYLES.index(k)))
    total = sum(counts.values())
    out = sorted(sn for sn, lab in labels.items() if lab != ref)
    dominant = counts[ref] * 2 > total
    return (ref if dominant else None), counts, out


def check_and_fix(ep: dict, style_idx: int) -> dict:
    """Label the set, redraw the outliers once, re-check once. Never raises, never blocks."""
    import character
    import charcheck
    import gen_images

    shots = {i: (sc.get("shot") or "").strip().lower()
             for i, sc in enumerate(ep.get("scenes") or [], 1)}
    imgs = [(i, ROOT / "scenes" / f"scene{i}.png") for i in sorted(shots)
            if (ROOT / "scenes" / f"scene{i}.png").exists()]
    if not imgs:
        print("style check: no scene images", flush=True)
        return {}

    stats = None
    numeric = []
    try:
        import consistency
        stats = consistency.report(imgs)
        numeric = consistency.numeric_outliers((stats or {}).get("rows") or {}, shots)
        if numeric:
            print(f"style measure: scene(s) {numeric} sit outside the set on the numbers "
                  f"(flatness / colour count), whatever the labels say", flush=True)
    except Exception as e:
        print("style stats unavailable:", e, flush=True)

    rows = _rows(imgs)
    if not rows:
        print("style check unavailable - the art style is unchecked this build, the pre-publish "
              "gate still runs", flush=True)
        return _write({"unavailable": True, "stats": stats})

    labels = _labels(rows)
    ref, counts, outliers = verdict(labels, shots)
    print(f"style check: labels {counts} by scene "
          f"{ {sn: labels[sn] for sn in sorted(labels)} }", flush=True)
    # main 2026-12-16: the labels can agree while the drawing does not. A set labelled
    # {flat_cartoon: 10} ranged 0.03-0.45 in flatness and 1384-7889 in colour count, and the
    # review saw the cat change rendering at least three times. When the numbers name scenes the
    # labels did not, say so and redraw them too - same bounded budget, same one retry.
    if numeric:
        extra_numeric = [sn for sn in numeric if sn not in outliers]
        if extra_numeric and not outliers:
            print(f"style check: the labels say one style but the numbers disagree on "
                  f"{extra_numeric} - treating them as outliers", flush=True)
        outliers = sorted(set(outliers) | set(numeric))
    ref_used, want, why = reference_for(ref, style_idx, counts)
    off = sorted(sn for sn, lab in labels.items() if lab != ref_used) if ref_used else outliers
    # main 2026-12-25: a 3D frame is named by itself, and it goes first in the redraw queue.
    d3 = three_d(labels)
    if d3 and ref_used and ref_used != "cel_3d":
        print(f"style check: 3D RENDER IN A NON-3D EPISODE - scene(s) {d3} read cel_3d; a 3D frame "
              "does not pass here, whatever the rest of the set reads", flush=True)
    if ref is None and ref_used:
        print("style check: NO DOMINANT STYLE - the scenes disagree about how they are drawn, "
              f"worst first {outliers}; measuring them against {why} ({ref_used}) instead",
              flush=True)
    if not off:
        print(f"style check: every scene reads {ref_used or ref}", flush=True)
        return _write({"reference": ref_used, "reference_source": why, "counts": counts,
                       "labels": {str(k): v for k, v in sorted(labels.items())},
                       "outliers": [], "three_d": d3, "stats": stats})
    if ref_used:
        print(f"style check: scene(s) {off} do not read {ref_used} ({why}) "
              f"({ {sn: labels[sn] for sn in off} })", flush=True)
    else:
        print("style check: the intended style is unknown too - the redraws will be compared "
              "with each other, not with a style", flush=True)

    queue = ([sn for sn in d3 if sn in off and ref_used != "cel_3d"]
             + [sn for sn in off if sn not in d3 or ref_used == "cel_3d"])
    redraw = queue[:MAX_REDRAW]
    if redraw:
        print(f"style check: redrawing scene(s) {redraw} once with the episode's locked style",
              flush=True)
        extra = redraw_text(style_idx, ref_used)
        print(f"style check: redraw instruction: {extra}", flush=True)
        merged = dict(labels)
        attempts = {}
        left, quota = [], False
        for sn in redraw:
            r = _redraw_until(ep, style_idx, ref_used, sn, extra, merged, attempts)
            if r == "quota":
                quota = True
                break
            if r == "off":
                left.append(sn)
        if quota:
            return _write({"reference": ref_used, "reference_source": why, "counts": counts,
                           "outliers": off, "redrawn": redraw, "still_off": left,
                           "attempts": {str(k): v for k, v in sorted(attempts.items())},
                           "three_d": d3, "note": "quota out during the redraw", "stats": stats})
        if not ref_used:
            print(f"style check round 2: redraws read "
                  f"{[merged.get(s) for s in redraw]} - no reference to judge them against",
                  flush=True)
        elif left:
            print(f"STYLE FLAG: scene(s) {left} still read {[merged.get(s) for s in left]} "
                  f"after {ATTEMPTS} redraws - publishing with the flag, review after", flush=True)
        else:
            print("style check round 2: the redraws came back in the episode's style", flush=True)
        return _write({"reference": ref_used, "reference_source": why, "counts": counts,
                       "labels": {str(k): v for k, v in sorted(merged.items())},
                       "outliers": off, "redrawn": redraw, "still_off": left,
                       "attempts": {str(k): v for k, v in sorted(attempts.items())},
                       "three_d": d3, "stats": stats})

    return _write({"reference": ref_used, "reference_source": why, "counts": counts,
                   "outliers": off, "redrawn": [], "three_d": d3,
                   "note": "outliers over the redraw cap were left alone", "stats": stats})



def recheck_final(ep: dict, style_idx: int) -> dict:
    """Re-check the art style of the FINAL art, after the character redraws (main 2026-12-23).

    The style pass runs before character_fix, so a scene redrawn for its identity is never
    style-checked in the form it ships in. Today's 09Z Short did exactly that: the style pass read
    all five scenes as flat_cartoon at 05:03:06, the character pass then redrew scenes 1, 4 and 5
    at 05:03:07-14, and the redrawn last scene - the end card the comment question sits on - came
    back as a glossy 3D render and published while every log line said the set was one style.

    Every scene the character pass redrew is re-checked here, and so is the last scene (the end
    card) whether or not it was redrawn, because that is the frame that carries the question. The
    comparison is the episode's INTENDED style, not the set's own majority: a majority cannot see
    a single drifting frame. One redraw, then a flag; never raises, never blocks the slot.
    """
    import gen_images

    scenes = ep.get("scenes") or []
    if not scenes:
        return {}
    # main 2026-12-23, after the 18Z long: three of its ten scenes were 3D renders (28.6s, 36.6s)
    # and the recheck only looked at the redrawn scenes plus the end card. Every scene is checked
    # here, in the form it ships in; one vision call covers the whole set.
    # The reference is the style the episode is actually drawn in, not the label the descriptor
    # happens to spell out. The 18Z long tonight was drawn flat_cartoon in all ten scenes while its
    # style descriptor read "painterly": comparing the end card against "painterly" redrew it with
    # the painterly wording, which is why that redraw could not pull it flat. The first pass
    # already recorded the reference it used, so that wins; the descriptor is only the fallback.
    want, why = None, "no reference"
    try:
        prev = json.loads((ROOT / "scenes" / "style_state.json").read_text(encoding="utf-8")) or {}
    except Exception:
        prev = {}
    if prev.get("reference"):
        want, why = prev["reference"], "the first pass's reference"
    if not want:
        want = intended_label(style_idx)
        why = "the episode's intended style" if want else "no reference"
    imgs = [(sn, ROOT / "scenes" / f"scene{sn}.png") for sn in range(1, len(scenes) + 1)
            if (ROOT / "scenes" / f"scene{sn}.png").exists()]
    if not imgs:
        print("style recheck: no final images to check", flush=True)
        return {}
    checked = [sn for sn, _ in imgs]
    print(f"style recheck: final art of scene(s) {checked} (the end card included), "
          f"reference style {want} ({why})", flush=True)
    rows = _rows(imgs)
    if not rows:
        print("style recheck unavailable - the final art is unchecked this build", flush=True)
        return _write_final({"unavailable": True, "checked": checked})
    labels = _labels(rows)
    print(f"style recheck: labels { {sn: labels.get(sn) for sn in checked} }", flush=True)
    if not want:
        print("style recheck: the intended style is unknown - nothing to compare against",
              flush=True)
        return _write_final({"checked": checked, "labels": labels})
    off = [sn for sn in checked if labels.get(sn) not in (None, want)]
    # main 2026-12-25: a repair's own redraw lands in the final art, so a 3D frame is named here.
    d3 = three_d(labels)
    if d3 and want != "cel_3d":
        print(f"style recheck: 3D RENDER IN A NON-3D EPISODE - scene(s) {d3} read cel_3d in the "
              "final art; a 3D frame does not pass here", flush=True)
    if not off:
        print(f"style recheck: the final art reads {want}", flush=True)
        return _write_final({"checked": checked, "labels": labels, "still_off": []})
    print(f"style recheck: scene(s) {off} read {[labels.get(sn) for sn in off]}, not {want}; "
          f"up to {ATTEMPTS} redraws each with the episode's locked style", flush=True)
    drawn, merged, left, attempts = [], dict(labels), [], {}
    queue = ([sn for sn in d3 if sn in off and want != "cel_3d"]
             + [sn for sn in off if sn not in d3])
    for sn in queue[:MAX_REDRAW]:
        r = _redraw_until(ep, style_idx, want, sn, redraw_text(style_idx, want), merged, attempts)
        if r == "quota":
            break
        drawn.append(sn)
        if r == "off":
            left.append(sn)
    left += [sn for sn in queue[MAX_REDRAW:] if merged.get(sn) not in (None, want)]
    if left:
        print(f"STYLE FLAG: scene(s) {left} still read {[merged.get(sn) for sn in left]} after the "
              "redraws - publishing with the flag, review after", flush=True)
    else:
        print("style recheck round 2: the final art came back in the episode's style", flush=True)
    return _write_final({"checked": checked, "labels": merged, "redrawn": drawn,
                         "still_off": left, "three_d": d3,
                         "attempts": {str(k): v for k, v in sorted(attempts.items())}})


def _write_final(state: dict) -> dict:
    """Merge the final-art result into style_state.json without losing the first pass."""
    try:
        path = ROOT / "scenes" / "style_state.json"
        try:
            cur = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            cur = {}
        cur["final"] = state
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print("style state not written:", e, flush=True)
    return state


def _write(state: dict) -> dict:
    try:
        (ROOT / "scenes").mkdir(exist_ok=True)
        (ROOT / "scenes" / "style_state.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print("style state not written:", e, flush=True)
    return state


if __name__ == "__main__":
    ep = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    check_and_fix(ep, int(ep.get("art_style_idx") or 0))
