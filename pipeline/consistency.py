"""How alike are this episode's scene images? (main 2026-12-15)

Episode HSN5BT0lW5c shipped five art styles in forty seconds - flat cartoon, drawn scene,
photoreal white cat, photoreal cat on a tap, 3D render - because repair prompts carried their
own style words and because nothing measured the set. A viewer reads that as pasted stock
images, which costs more retention than a frozen frame.

This module is the measurement, not the judgement: plain PIL statistics, no API, no quota.
It reports per-scene numbers and how far the set spreads, so the log carries evidence even
when the vision model is down. stylecheck.py makes the style call itself.

Every metric here is content-blind on purpose: a wide establishing shot and a close-up of the
same style must not look like two styles, so the numbers describe HOW the image is drawn
(flatness, colour count, edge energy, palette) rather than what it shows.
"""
import pathlib

try:
    from PIL import Image, ImageFilter, ImageStat
except Exception as _pillow_error:  # pragma: no cover - the pipeline always has Pillow
    # main 2026-12-15: this used to set Image = None in silence, so every scene failed with
    # "'NoneType' object has no attribute 'open'" and the log said nothing about why. Keep the
    # fallback, but carry the reason so the stats line can name it.
    Image = None
    PILLOW_ERROR = f"{type(_pillow_error).__name__}: {_pillow_error}"
else:
    PILLOW_ERROR = ""


def stats(path) -> dict:
    """One scene's numbers. Raises if Pillow is missing; callers treat that as unavailable."""
    if Image is None:
        raise RuntimeError(f"Pillow is not importable ({PILLOW_ERROR})")
    im = Image.open(path).convert("RGB")
    w, h = im.size
    # Scenes are 1024x1024 model output, but a caller may hand us a frame with captions or
    # blurred side bars: keep the middle, drop the outer edges.
    if w > 32 and h > 32:
        im = im.crop((int(w * 0.10), int(h * 0.06), int(w * 0.90), int(h * 0.78)))
    im = im.resize((192, 192))
    luma = im.convert("L")
    lo = luma.filter(ImageFilter.MinFilter(3))
    hi = luma.filter(ImageFilter.MaxFilter(3))
    a = list(luma.getdata())
    b = list(lo.getdata())
    c = list(hi.getdata())
    flat = sum(1 for x, y, z in zip(a, b, c) if y == z) / max(1, len(a))
    # main 2026-12-15: the first live build lost the whole stats block here. A plain set count on a
    # small thumbnail cannot fail the way a quantise/getcolors call can, and it measures the same
    # thing: how many distinct colours the drawing actually uses.
    small = im.resize((96, 96))
    colours = len(set(small.getdata()))
    edge = ImageStat.Stat(luma.filter(ImageFilter.FIND_EDGES)).mean[0]
    sat = ImageStat.Stat(im.convert("HSV").split()[1]).mean[0]
    # main 2026-12-21: flatness and colour count both passed a Short whose reviewer saw three or
    # four renderings in one 18-second video. A coarse palette histogram catches what those two
    # miss: the same drawing rendered flat, soft and 3D-ish has a different palette in each.
    q = im.resize((64, 64)).quantize(colors=64, method=Image.MEDIANCUT).convert("RGB")
    hist = [0.0] * 64
    for r, g, b in q.getdata():
        hist[(r // 64) * 16 + (g // 64) * 4 + (b // 64)] += 1.0
    total = sum(hist) or 1.0
    hist = [round(h / total, 4) for h in hist]
    return {"flat": round(flat, 3), "colours": colours, "edge": round(edge, 1), "sat": round(sat, 1),
            "hist": hist}


def spread(rows: list) -> dict:
    """How far apart the set is on each axis: max-min over the scenes, plus the median.

    A locked style keeps every axis narrow. There is no pass/fail here: the numbers go into
    the log next to the vision verdict so a human review can see the size of the problem, and
    so a later week can compare one episode's spread against another's."""
    if not rows:
        return {}
    out = {"scenes": len(rows)}
    for key in ("flat", "colours", "edge", "sat"):
        vals = sorted(r[key] for r in rows if key in r)
        if not vals:
            continue
        out[key] = {"min": vals[0], "max": vals[-1], "spread": round(vals[-1] - vals[0], 3)}
    return out


def measure(paths) -> dict:
    """{scene_number: stats} for whatever files exist. Never raises: an unreadable file is skipped."""
    out = {}
    for n, p in paths:
        try:
            out[n] = stats(p)
        except Exception as e:
            out[n] = {"error": str(e)[:80]}
    return out


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return 0.0
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def numeric_outliers(rows: dict, shots: dict = None, mad_k: float = 3.0) -> list:
    """Scenes whose NUMBERS disagree with the rest of the set, ignoring detail inserts.

    main 2026-12-16: the Aswan episode scored {flat_cartoon: 10} from the vision labels - a clean
    set - while the same build's numbers ranged flatness 0.03 to 0.45 and colour count 1384 to
    7889. The labels voted unanimously and had the only power to act, so the numbers were printed
    and ignored. This is the second vote: a scene whose flatness sits more than mad_k robust
    deviations from the set's median, or whose colour count is under half it, is an outlier even
    when the label agrees.

    Detail inserts are excluded: an object still life is legitimately flatter than a scene with
    characters, and flagging every insert would spend the redraw budget on the one shot that is
    supposed to look simple."""
    shots = shots or {}
    keep = {n: r for n, r in rows.items()
            if "error" not in r and (shots.get(n) or "") != "detail"}
    if len(keep) < 4:
        return []
    flats = [r["flat"] for r in keep.values()]
    cols = [r["colours"] for r in keep.values()]
    mf, mc = median(flats), median(cols)
    mad = median([abs(f - mf) for f in flats]) or 0.02
    # Palette distance: how far each scene's colour mix sits from the set's median mix.
    hists = {n: r.get("hist") for n, r in keep.items() if isinstance(r.get("hist"), list)}
    hd, hmed, hmad = {}, 0.0, 0.0
    if len(hists) >= 4:
        hmed = [median([h[i] for h in hists.values()]) for i in range(64)]
        hd = {n: round(sum(abs(h[i] - hmed[i]) for i in range(64)), 4) for n, h in hists.items()}
        hmed_d = median(list(hd.values()))
        hmad = median([abs(v - hmed_d) for v in hd.values()]) or 0.01
        hd = {n: v for n, v in hd.items() if v > max(hmed_d + mad_k * hmad, 0.35)}
    out = []
    for n, r in keep.items():
        # Two-sided on both measures. The review of the Aswan episode put the drift at BOTH ends:
        # a painted cat at 6.5 s (7889 colours, flatness 0.03) and a soft large-eyed close-up at
        # 21.5 s (1384 colours, 0.45). A rule that only caught the "too simple" end would have
        # missed the painted cat, which is the more visible of the two.
        if (r["flat"] > mf + mad_k * mad
                or (mc and (r["colours"] < 0.6 * mc or r["colours"] > 1.6 * mc))
                or n in hd):
            out.append(n)
    return sorted(out)


def report(paths) -> dict:
    """Print the per-scene table and the spread, and return both for the caller's log line."""
    rows = measure(paths)
    good = {n: r for n, r in rows.items() if "error" not in r}
    if not good:
        # main 2026-12-15: the first live build printed only "no scene images to measure" and the
        # reason was swallowed, so the numbers were missing with no way to tell why.
        if rows:
            for n in sorted(rows):
                print(f"style stats: scene {n} unreadable ({rows[n].get('error')})", flush=True)
        else:
            print("style stats: no scene images to measure", flush=True)
        return {"rows": rows, "spread": {}}
    print("style stats (flatness / distinct colours / edge energy / saturation):", flush=True)
    for n in sorted(good):
        r = good[n]
        print(f"  scene {n}: flat {r['flat']:.2f}  colours {r['colours']:5d}  "
              f"edge {r['edge']:5.1f}  sat {r['sat']:5.1f}", flush=True)
    sp = spread(list(good.values()))
    print("style stats spread: " + "  ".join(
        f"{k} {v['min']}->{v['max']}" for k, v in sp.items() if k != "scenes"), flush=True)
    return {"rows": rows, "spread": sp}


if __name__ == "__main__":
    import sys
    root = pathlib.Path(__file__).resolve().parent.parent
    paths = []
    for i in range(1, 13):
        p = root / "scenes" / f"scene{i}.png"
        if p.exists():
            paths.append((i, p))
    report(paths)
