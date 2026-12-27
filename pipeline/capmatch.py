"""A caption may name only what its final frame actually shows (main 2026-12-24).

The caption review compares each caption with its scene's image_prompt - the words sent to the
drawing model - not with the picture that came back. A render that drops the named subject still
passes it. In the 2026-12-24 09Z Short the caption at 12.0s read "الغراب يطير بأجنحة ورقية ماسك
السندوتش في منقاره" over a close-up of Basbusa's face, Ghorab no more than a beak at the frame
edge, and the review had nothing to say because the prompt did name him.

This is the check against the frame that ships. One vision call reads every final scene image
against its own caption and names what the caption says that the picture does not hold.

- Silent slot: the caption is burned-in text and nothing else, so it is rewritten to describe the
  frame it sits on - the parent's rule, "أعد كتابة الكابشن على اللي في الكادر فعلًا".
- Narrated long slot: the caption IS the recorded voice, and the voice was made before the images,
  so rewriting the line would desync the audio. There the FRAME moves: one redraw naming the
  subject, "ولو مش ممكن غيّر الكادر".
- Anything still off after that is flagged in scenes/caption_match_state.json, which main.py turns
  into the gate flag caption_match. The episode still publishes: continuity beats a perfect set,
  and the review needs the fact.

Never raises, never blocks a slot. Off with CAPTION_MATCH=0.
"""
import base64
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE = ROOT / "scenes" / "caption_match_state.json"

MAX_REDRAW = 2      # same bounded budget the style and character passes spend
MAX_REWRITE = 4

PROMPT = """You check the on-screen captions of one Arabic cartoon episode against the pictures
that were actually drawn for them. Each scene below comes with its caption and its image.

For EACH scene answer:
1. named: the concrete things the caption names - a character, an animal, an object, a visible
   place detail. Skip abstractions, feelings, time words and bare verbs. Use the caption's own
   words.
2. missing: the items from that list that the image does NOT show at all. Something a viewer can
   see, even partly, even at the edge of the frame, is shown and does not belong here. A thing
   named twice counts once.
3. shows: what the image actually shows, in English, at most 12 words, plain description.
4. describes: true only if the caption describes what THIS frame shows - the same subject doing the
   same action. False when the caption names a subject or an action the frame does not carry. A
   close-up of the cat's face does NOT carry a caption about the crow holding iron: the crow is a
   beak at the edge and the action happens elsewhere.

Judge only what is visible in that image. Never use what a caption says to decide what the image
holds. A close-up of a face shows that face, not the action happening off-frame.

Reply STRICT JSON only, one entry per image in the order given:
[{"scene": 1, "named": ["..."], "missing": ["..."], "shows": "...", "describes": true}, ...]"""

REWRITE = """Rewrite the on-screen caption of one scene of an Arabic cartoon Short so that it
names only what the frame really shows.

You get the caption as written, what the frame actually shows, and the things the caption names
that the frame does not show. Keep the same beat of the story where the frame allows it, drop
everything the frame does not show, and return ONE complete Egyptian Arabic sentence of 5-9 words
with a subject and a verb - no question, no dialogue, no part numbers. Also return the same
sentence in plain English, 5-9 words.
Reply STRICT JSON only: {"caption": "...", "caption_en": "..."}"""

REDRAW = ("This frame must clearly show {things} - the caption on screen names it, so a viewer has "
          "to see it in the picture. Show it large and unmistakable in the middle of the frame, "
          "not as a detail at the edge. Keep the episode's cast exactly as it is: one cat only, "
          "Basbusa the small orange kitten with the blue scarf - no second cat, no kitten, no "
          "other orange animal anywhere in the frame.")


def _parse(text):
    s = (text or "").strip()
    s = s[s.find("["): s.rfind("]") + 1]
    return json.loads(s)


def _caption(sc):
    return (sc.get("caption") or sc.get("narration") or "").strip()


def _rows(imgs, scenes):
    """One vision call over (scene_no, path) pairs. None when no model answered."""
    import charcheck
    parts = [{"text": PROMPT}]
    for sn, p in imgs:
        # main 2026-12-26: a scene with no caption is still read, so the coverage step has its
        # frame description. "(none yet)" keeps the model from judging an empty caption.
        parts.append({"text": f"scene {sn}: caption: {_caption(scenes[sn - 1]) or '(none yet)'}"})
        parts.append({"inline_data": {"mime_type": "image/png",
                                      "data": base64.b64encode(p.read_bytes()).decode()}})
    for model in charcheck.MODELS:
        for _attempt in range(2):
            try:
                rows = _parse(charcheck.ask(model, parts))
                print("caption match model:", model, flush=True)
                return rows
            except Exception as e:
                print(f"caption match model {model} failed: {e}", flush=True)
    return None


def _verdicts(rows, scenes=None):
    """({scene: [named things the frame lacks]}, {scene: what the frame shows}).

    `scenes` given: a scene with no caption is only read for what its frame shows - there is no
    caption to match yet (main 2026-12-26)."""
    missing, shows = {}, {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        try:
            sn = int(r.get("scene"))
        except Exception:
            continue
        blank = bool(scenes) and 1 <= sn <= len(scenes) and not _caption(scenes[sn - 1])
        miss = [str(x).strip() for x in (r.get("missing") or []) if str(x).strip()]
        # main 2026-12-25: the caption has to describe THIS frame - who/what and the action. The
        # 18Z long's scene 9 read "the crow holds the vibrating iron in sea spray" over a close-up
        # of Basbusa's face, and passed, because only named things were checked.
        if r.get("describes") is False and not blank and "the action the caption names" not in miss:
            miss.append("the action the caption names")
        if blank:  # no caption yet: the coverage step writes one from this frame
            miss = []
        if miss:
            missing[sn] = miss
        shows[sn] = str(r.get("shows") or "").strip()
    return missing, shows


def _text_call(user):
    import standalone
    return standalone._premise_call(user)


def _valid(cap):
    import standalone
    words = cap.split()
    if not 4 <= len(words) <= 10:
        return False
    return words[-1].strip(".,!?،؛:") not in standalone.CAPTION_PARTICLES


def _redraw(sn, ep, style_idx, extra):
    import gen_images
    gen_images.gen_one(sn, ep["scenes"][sn - 1], style_idx, extra)


def _write(state):
    try:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        print("caption match state not written:", e, flush=True)
    return state


def fix(ep, style_idx):
    """Check every caption against its final frame, repair what can be repaired, flag the rest."""
    if os.environ.get("CAPTION_MATCH", "1") == "0":
        print("caption match off for this build (CAPTION_MATCH=0)", flush=True)
        return _write({"skipped": "CAPTION_MATCH=0"})
    scenes = ep.get("scenes") or []
    if not scenes:
        return _write({"skipped": "no scenes"})
    import mode
    speaking = mode.is_speaking()
    imgs = [(sn, ROOT / "scenes" / f"scene{sn}.png") for sn in range(1, len(scenes) + 1)
            if (ROOT / "scenes" / f"scene{sn}.png").exists()]
    if not imgs:
        print("caption match: no final images to check", flush=True)
        return _write({"unavailable": True})
    rows = _rows(imgs, scenes)
    if not rows:
        print("caption match unavailable - the captions ship unchecked this build", flush=True)
        return _write({"unavailable": True})

    missing, shows = _verdicts(rows, scenes)
    # main 2026-12-26: every scene carries one sentence. The 26 Dec 09Z Short published with
    # captions on 2 of 5 scenes (the script pass emptied the rest) and the story could not be
    # followed without sound. A scene with no caption gets one written from its own frame.
    blank = [sn for sn in range(1, len(scenes) + 1) if not _caption(scenes[sn - 1])]
    written = []
    if blank and not speaking:
        for sn in blank:
            try:
                text = _text_call(
                    "Write ONE on-screen caption for a silent cartoon scene. It must describe only "
                    "what this frame shows, in one complete Egyptian Arabic sentence of 5-9 words "
                    "with a subject and a verb - no question, no dialogue, no part numbers.\n"
                    f"frame shows: {shows.get(sn, '') or 'the scene as drawn'}\n"
                    'Reply STRICT JSON only: {"caption": "...", "caption_en": "..."}')
                d = json.loads(text[text.find("{"): text.rfind("}") + 1])
            except Exception as e:
                print(f"caption for empty scene {sn} skipped: {e}", flush=True)
                continue
            new_cap = str(d.get("caption") or "").strip()
            if not _valid(new_cap):
                print(f"caption for empty scene {sn} did not come back as a whole sentence "
                      f"({new_cap!r})", flush=True)
                continue
            scenes[sn - 1]["caption"] = new_cap
            if str(d.get("caption_en") or "").strip():
                scenes[sn - 1]["caption_en"] = str(d["caption_en"]).strip()
            written.append(sn)
        if written:
            print("caption written for a scene that had none: "
                  + ", ".join(f"scene {i}" for i in written), flush=True)
            try:
                (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
            except OSError as e:
                print("written captions NOT saved to episode.json:", e, flush=True)
        if blank and not written:
            print(f"scene(s) {blank} still have no caption", flush=True)
    if not missing:
        print(f"caption match: every caption names only what its frame shows "
              f"({len(imgs)} scene(s) read)", flush=True)
        return _write({"checked": len(imgs), "rewritten": written, "redrawn": [], "still_off": [],
                       "blank": blank})

    print("caption match: caption names what its frame does not show - "
          + "; ".join(f"scene {sn}: {', '.join(v)}" for sn, v in sorted(missing.items())),
          flush=True)

    rewritten, needs_frame, kept_detail = [], [], []
    for sn in sorted(missing):
        if sn > len(scenes):
            continue
        sc = scenes[sn - 1]
        # main 2026-12-24: an object insert is never redrawn for its caption. The 18Z long redrew
        # its key insert and got a grey green-eyed cat sitting on the key: an object shot has no
        # character to hold on to, so the model invents one. Those stay with their caption (the
        # silent slot re-cuts it below) or with the flag.
        if (sc.get("shot") or "").strip().lower() == "detail":
            if speaking:
                print(f"caption match: scene {sn} is an object insert - not redrawn for its "
                      "caption, flagged instead", flush=True)
                kept_detail.append(sn)
                continue
        if speaking:
            # the caption is the recorded voice here; the frame is what may move
            needs_frame.append(sn)
            continue
        if len(rewritten) >= MAX_REWRITE:
            needs_frame.append(sn)
            continue
        try:
            text = _text_call(REWRITE + f"\ncaption: {_caption(sc)}\nframe shows: {shows.get(sn, '')}"
                              f"\nnames what the frame does not show: {', '.join(missing[sn])}")
            d = json.loads(text[text.find("{"): text.rfind("}") + 1])
        except Exception as e:
            print(f"caption rewrite for scene {sn} skipped: {e}", flush=True)
            needs_frame.append(sn)
            continue
        new = str(d.get("caption") or "").strip()
        if not _valid(new):
            print(f"caption rewrite for scene {sn} did not come back as a whole sentence "
                  f"({new!r}) - the frame moves instead", flush=True)
            needs_frame.append(sn)
            continue
        sc["caption"] = new
        if str(d.get("caption_en") or "").strip():
            sc["caption_en"] = str(d["caption_en"]).strip()
        rewritten.append(sn)

    if rewritten:
        print("caption rewritten to match its frame: "
              + ", ".join(f"scene {i}" for i in rewritten), flush=True)
        # gen_images writes episode.json once, before the draw, and assemble.py reads the captions
        # back off disk: a rewrite that is not saved here never reaches the burned-in line.
        try:
            (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
            print("rewritten captions saved to episode.json", flush=True)
        except OSError as e:
            print("rewritten captions NOT saved to episode.json:", e, flush=True)

    redrawn = []
    for sn in needs_frame[:MAX_REDRAW]:
        extra = REDRAW.format(things=", ".join(missing.get(sn) or []))
        try:
            _redraw(sn, ep, style_idx, extra)
            redrawn.append(sn)
            print("scene redrawn so its frame holds what the caption names:", sn, flush=True)
        except Exception as e:
            if type(e).__name__ == "QuotaOut":
                print("caption redraw skipped (image quota out): keeping the images we have",
                      flush=True)
                break
            print(f"caption redraw of scene {sn} failed: {e}", flush=True)

    # One more look at the frames that changed, so the flag is about the art that ships.
    still_off = list(kept_detail)
    again = [(sn, ROOT / "scenes" / f"scene{sn}.png") for sn in sorted(set(rewritten) | set(redrawn))
             if (ROOT / "scenes" / f"scene{sn}.png").exists()]
    if again:
        rows2 = _rows(again, scenes)
        if rows2 is not None:
            missing2, _ = _verdicts(rows2, scenes)
            still_off = sorted(set(still_off) | set(missing2))
            if still_off:
                print("caption still names what its frame does not show: "
                      + "; ".join(f"scene {sn}: {', '.join(missing2[sn])}" for sn in still_off),
                      flush=True)
            else:
                print("caption match: the repaired scenes now match their frames", flush=True)

    return _write({"checked": len(imgs), "rewritten": sorted(set(rewritten) | set(written)),
                   "redrawn": redrawn, "still_off": still_off, "speaking": speaking,
                   "blank": blank})
