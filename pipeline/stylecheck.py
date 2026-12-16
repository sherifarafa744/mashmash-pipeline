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
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

ROOT = pathlib.Path(__file__).resolve().parent.parent

STYLES = ("flat_cartoon", "cel_3d", "painterly", "photoreal", "other")

PROMPT = """You check the art style of scene images from ONE cartoon episode before it is
published. Every image is supposed to be drawn in a single style. They are not always.

For EACH image, label the rendering style with exactly one of these words:
- flat_cartoon: flat 2D cartoon or vector illustration, bold clean outlines, large areas of
  flat colour, simple shading. A children's picture book looks like this.
- cel_3d: a 3D render with cel shading, smooth rounded volumes, like a Pixar or game character.
- painterly: painted or watercolour illustration, visible brush texture, soft edges.
- photoreal: a photograph or a photorealistic render - real fur, real light, real camera lens.
- other: none of the above, or the image is unreadable.

Judge only HOW it is drawn, never WHAT it shows: a wide shot and a close-up in the same style
get the same label.

Reply STRICT JSON only, one entry per image in the order given:
[{"scene": 1, "style": "flat_cartoon"}, ...]"""

MAX_REDRAW = 2

# main 2026-12-15: the first live build redrew two scenes with the locked descriptor verbatim and
# both came back reading cel_3d again. The reason is in the descriptor itself: every style in
# character.STYLES ends with "soft cel shading", and cel shading is what a 3D render looks like.
# Asking again with the same words cannot pull a scene flat, so the redraw says what NOT to draw.
REDRAW = ("Draw this as flat 2D cartoon art, the same look as the other scenes of this episode: "
          "thick clean black outlines, large areas of flat colour, no gradients, no 3D render, "
          "no volumetric shading, no soft studio lighting, no photorealism, no camera depth of field.")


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
    if ref is None:
        print("style check: NO DOMINANT STYLE - the scenes disagree about how they are drawn, "
              f"worst first {outliers}. The lock did not hold for this set.", flush=True)
    elif not outliers:
        print(f"style check: every scene reads {ref}", flush=True)
        return _write({"reference": ref, "counts": counts, "outliers": [], "stats": stats})
    else:
        print(f"style check: scene(s) {outliers} do not read {ref} like the rest "
              f"({ {sn: labels[sn] for sn in outliers} })", flush=True)

    redraw = outliers[:MAX_REDRAW]
    if redraw:
        print(f"style check: redrawing scene(s) {redraw} once with the episode's locked style",
              flush=True)
        extra = REDRAW
        print(f"style check: redraw instruction: {extra}", flush=True)
        for sn in redraw:
            try:
                gen_images.gen_one(sn, ep["scenes"][sn - 1], style_idx, extra)
                print("scene redrawn:", sn, "style", flush=True)
            except gen_images.QuotaOut:
                print("style redraw skipped (image quota out): keeping the images we have",
                      flush=True)
                return _write({"reference": ref, "counts": counts, "outliers": outliers,
                               "redrawn": [], "note": "quota out before the redraw",
                               "stats": stats})
            except Exception as e:
                print(f"style redraw of scene {sn} failed: {e}", flush=True)

        again = _rows([(i, ROOT / "scenes" / f"scene{i}.png") for i in redraw
                       if (ROOT / "scenes" / f"scene{i}.png").exists()])
        if not again:
            print("style check round 2 unavailable - the redraws are unchecked, the pre-publish "
                  "gate still runs", flush=True)
            return _write({"reference": ref, "counts": counts, "outliers": outliers,
                           "redrawn": redraw, "note": "redraws unchecked (vision unavailable)",
                           "stats": stats})
        labels2 = _labels(again)
        left = [sn for sn in redraw if labels2.get(sn) not in (None, ref)]
        if left:
            print(f"STYLE FLAG: scene(s) {left} still read {[labels2.get(s) for s in left]} "
                  f"after the redraw - publishing with the flag, review after", flush=True)
        else:
            print("style check round 2: the redraws came back in the episode's style", flush=True)
        return _write({"reference": ref, "counts": counts, "outliers": outliers,
                       "redrawn": redraw, "still_off": left, "stats": stats})

    return _write({"reference": ref, "counts": counts, "outliers": outliers, "redrawn": [],
                   "note": "outliers over the redraw cap were left alone", "stats": stats})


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
