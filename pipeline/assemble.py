"""Assemble the Short: per-scene Ken Burns zoom, crossfades, subtitles, voice.

Subtitle style fix vs the first preview: font 54 and 90px side margins so
long lines never clip the frame edges (scenes 1 and 6 clipped at 62/70).
"""
import json, math, os, pathlib, re, subprocess, sys

import mode as _mode  # long-slot duration governor (Sherif 2026-12-07)

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONTDIR = "/usr/share/fonts/truetype/noto"
STYLE = ("Noto Naskh Arabic,72,&H00FFFFFF,&H000000FF,&H00141414,&H96000000,"
         "0,0,0,0,100,100,0,0,1,4,1,2,90,90,220,1")
# Big top-of-frame hook text for the first 2 seconds (yellow, bold, outlined).
HOOK_STYLE = ("Noto Naskh Arabic,130,&H0000D7FF,&H000000FF,&H00141414,&H96000000,"
              "1,0,0,0,100,100,0,0,1,5,2,8,60,60,300,1")

# Karaoke caption line (3 words at a time, active word yellow): big, bold, thick outline.
CAP_STYLE = ("Cap,Noto Naskh Arabic,92,&H00FFFFFF,&H000000FF,&H00141414,&H96000000,"
             "1,0,0,0,100,100,0,0,1,7,2,2,60,60,330,1")
# English caption line under the Arabic one: smaller, slightly dimmer, clear of the Arabic line above.
CAP_EN_STYLE = ("CapEN,Noto Sans,58,&H00E0E0E0,&H000000FF,&H00141414,&H96000000,"
                "0,0,0,0,100,100,0,0,1,4,1,2,60,60,212,1")
# Bilingual caption lines, placed line by line with an explicit \pos (see captions.py):
# position comes from the event, the style only carries the look.
CAPLINE_AR_STYLE = ("CapLineAr,Noto Naskh Arabic,92,&H00FFFFFF,&H000000FF,&H00141414,&H96000000,"
                    "1,0,0,0,100,100,0,0,1,7,2,2,0,0,0,1")
CAPLINE_EN_STYLE = ("CapLineEn,Noto Sans,56,&H00E0E0E0,&H000000FF,&H00141414,&H96000000,"
                    "0,0,0,0,100,100,0,0,1,4,1,2,0,0,0,1")

# Mystery format captions: 1-3 big words, centred low (captions.chunk_caption_events).
CAPBIG_STYLE = ("CapBig,Noto Naskh Arabic,112,&H00FFFFFF,&H000000FF,&H00141414,&H96000000,"
                "1,0,0,0,100,100,0,0,1,9,2,2,0,0,0,1")

CAPONE_STYLE = ("CapOne,Noto Naskh Arabic,132,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,"
                "1,0,0,0,100,100,0,0,1,10,0,5,0,0,0,1")
PARTCARD_STYLE = ("PartCard,Noto Sans,190,&H0037AFD4,&H000000FF,&H00141414,&H96000000,"
                  "1,0,0,0,100,100,0,0,1,8,3,5,0,0,0,1")
PARTCARDAR_STYLE = ("PartCardAr,Noto Naskh Arabic,110,&H0037AFD4,&H000000FF,&H00141414,&H96000000,"
                    "1,0,0,0,100,100,0,0,1,7,2,5,0,0,0,1")

def ts(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"0:{int(m):02d}:{s:05.2f}"

def max_piece() -> float:
    """Longest single shot in seconds. STATIC_RETRY=1 is the second assembly attempt the static
    check triggers (main 2026-12-13): tighter pieces and no held beats, so the retry is a
    different cut rather than the same render again."""
    return 4.0 if os.environ.get("STATIC_RETRY") == "1" else 5.5


LONG_PIECE_S = 1.85  # margin for frame rounding and the 2-second rendered limit
LONG_CARD_S = 3.0
MIN_SHOTS = 6  # a Short is never fewer pieces than this (Sherif 2026-12-21: it read as a still)


def piece_counts(piece_d: list, piece_hold: list, long_slot: bool = False) -> list:
    """How many pieces each scene is cut into, with a Short's floor applied.

    main 2026-12-21: the 17:00 Short read as two pictures in 18 seconds and Sherif asked for at
    least six shots in a Short. The top-up cuts the same stills sooner - no extra image, no extra
    spend, nothing that can delay the slot - and it prefers the longest non-hold scene so a held
    beat keeps its single slow push."""
    n = len(piece_d)
    if long_slot:
        cap = 1.4 if os.environ.get("STATIC_RETRY") == "1" else LONG_PIECE_S
        return [max(2 if i == 0 else 1, math.ceil(d / cap)) for i, d in enumerate(piece_d)]
    ks = [shot_count(piece_d[i], piece_hold[i] if i < len(piece_hold) else False, i == 0)
          for i in range(n)]
    if sum(ks) >= MIN_SHOTS:
        return ks
    while sum(ks) < MIN_SHOTS:
        cands = [x for x in range(n)
                 if not (piece_hold[x] if x < len(piece_hold) else False) and piece_d[x] >= 2.0]
        cands = cands or list(range(n))
        j = max(cands, key=lambda x: (piece_d[x], -x))
        ks[j] += 1
    return ks


def shot_count(d: float, hold: bool = False, first: bool = False) -> int:
    """How many moving pieces one scene is cut into (main 2026-12-13).

    A shot may not run past max_piece() seconds, holds included: a 14s held beat with a slow
    push-in read as a frozen frame on the 2026-12-13 18Z episode, and the review found the same
    shape on XfF8G0kC9aU. Scene 1 stays at two pieces for the opening punch-in.
    """
    piece = max_piece()
    if first:
        return 2
    if hold and d <= piece + 0.5:
        return 1
    if d < 3.4:
        return 1
    return max(2, int(math.ceil(d / piece)))


CARD_S = 1.8  # the question card always gets this much screen time at the end


def closing_card_windows(total, voice_dur, part_one, long_slot):
    """Question, then Part 2 teaser where applicable; total closing overlay <=3s.

    main 2027-01-02: this returned None whenever the card would start at or after its own end,
    and the caller then silently built no card at all - five episodes published without the
    question card while the build still reserved the tail for it. The silent slot is the case
    that bites: its voice track is generated at the episode's own length, so voice_dur + 0.25
    lands past the end of the card window. The card now always keeps at least CARD_S seconds at
    the end; a late voice can only push its start earlier, never cancel it.
    """
    if part_one:
        g0 = max(0.0, total - (1.45 if long_slot else 1.9))
        end = max(0.0, g0 - (0.05 if long_slot else 0.1))
        teaser = (g0, total) if total > g0 else None
    else:
        end, teaser = total, None
    start = max(0.0, voice_dur + 0.25)
    if long_slot:
        start = max(start, total - (LONG_CARD_S if part_one else 2.0))
    if end > 0.0:
        start = min(start, max(0.0, end - CARD_S))
    return ((start, end) if end > start else None), teaser


def slot_target(ep: dict) -> float:
    """The duration this episode's slot is built for, in seconds (long 45, short 22).

    main 2026-12-16: this read ep["long"], which episode.json does not carry - the slot is decided
    by mode.is_long() from PUBLISH_AT. So a 43.6s LONG episode was measured against the SHORT 22s
    limit, the length stop fired on a perfectly good episode, and the 18Z build died in assemble.
    Ask the same source that decided the format, and fall back to the recorded field only when the
    mode cannot be read."""
    try:
        return 45.0 if _mode.is_long() else 22.0
    except Exception:
        return 45.0 if ep.get("long") else 22.0


def wav_duration(path: pathlib.Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip())

try:
    _C = json.loads((ROOT / "config.json").read_text())
except Exception:
    _C = {}
OPEN_SFX = bool(_C.get("opening_sfx"))
TAIL = 0.35 if _C.get("tight_cut") else 1.2
NO_TOP_HOOK = bool(_C.get("no_top_hook"))
FADE_A = 0.3 if _C.get("tight_cut") else 0.9
FADE_V = 0.3 if _C.get("tight_cut") else 0.7
_FIN = (_C.get("finale") or {}).get(os.environ.get("ARC_DIR", ""))  # finale part number for this arc: no loop, normal fade out
LOOP_END = bool(_C.get("loop_end"))
LOOP_REUSE = bool(_C.get("loop_reuse_first"))
MUSIC_GAP = bool(_C.get("music_gap"))
if LOOP_END:
    FADE_V = 0.0  # hard end on the last frame (no fade to black) so it flows back into frame 1
    FADE_A = 0.08


def shot_motion(ep: dict, i: int, j: int, k: int, fr: int, hold: bool, hold_second: bool) -> dict:
    """How shot j of scene i moves: zoom start/end, pan direction, shake, frame count.

    main 2026-12-19: the silent Shorts caption every scene from +0.10s to its last frame, so the
    only caption-free moment in the finished video is the crossfade at the scene boundary - no
    frame is both text-free and unblended. The thumbnail then needs the video's own crop and zoom
    applied to the still, which means these numbers must live in one place: this function feeds
    the zoompan filter and is recorded in episode.json for the thumbnail to read."""
    shock_i = int(ep.get("shock_scene") or 3)
    shot_i = ((ep["scenes"][i - 1].get("shot") or "") if i - 1 < len(ep["scenes"]) else "").lower()
    if hold and not (i == shock_i and j == 0):
        m = {"z0": 1.12, "z1": 1.24} if hold_second else {"z0": 1.0, "z1": 1.12}
    elif i == shock_i and j == 0:
        m = {"z0": 1.15, "z1": 1.65, "shake": True}   # hard push-in on the face at the shock beat
    elif i == 1 and j == 0:
        m = {"z0": 1.12, "z1": 1.26}                  # punch-in
    elif _mode.is_long():
        # Long shots alternate wide motion and a distinctly tighter moving crop.
        # Never stretch the same slow push through a held pair or closing card.
        if j % 2 == 0:
            m = {"z0": 1.0, "z1": 1.30}
        else:
            m = {"z0": 1.42, "z1": 1.52, "pan": "ltr" if i % 2 else "rtl"}
    elif shot_i in ("close-up", "reaction") and j == 0:
        m = {"z0": 1.1, "z1": 1.4}                    # slow push on faces
    elif (j + i) % 2 == 0:
        m = {"z0": 1.0, "z1": 1.12}                   # slow zoom-in
    else:
        m = {"z0": 1.22, "z1": 1.22, "pan": "ltr" if i % 2 else "rtl"}  # side pan
    m["frames"] = fr
    return m


def zoompan_of(m: dict, fr: int) -> str:
    """The zoompan filter for a motion from shot_motion - the only place the filter is written."""
    z0, z1 = float(m["z0"]), float(m["z1"])
    z = f"z={z0:g}" if z1 == z0 else f"z='min({z0:g}+{z1 - z0:g}*on/{fr - 1},{z1:g})'"
    if m.get("pan"):
        frac = f"on/{fr - 1}" if m["pan"] == "ltr" else f"(1-on/{fr - 1})"
        x = f"x='(iw-iw/zoom)*{frac}'"
    else:
        x = "x='iw/2-(iw/zoom/2)'"
    return f"zoompan={z}:{x}:y='ih/2-(ih/zoom/2)'"


def main() -> None:
    global LOOP_END, LOOP_REUSE, FADE_V, FADE_A
    ep = json.loads((ROOT / "episode.json").read_text())
    # Comment question card: needs a beat of screen time after the voice ends.
    endq = (ep.get("end_question") or "").strip()
    tail = TAIL
    if endq:
        tail = 2.0
        if ep.get("part_no") == 1:
            tail = 3.6  # question card, then the gold PART 2 end card
        vd = wav_duration(ROOT / "voice_clean.wav") if (ROOT / "voice_clean.wav").exists() else 0.0
        if vd and vd + tail > 34.5 and not _mode.is_long():  # keep the final Short inside the 18-35s gate
            tail = max(1.2, 34.5 - vd)
    if _FIN and _FIN == ep.get("part"):
        LOOP_END = LOOP_REUSE = False
        FADE_V, FADE_A = (0.3, 0.9) if not _C.get("tight_cut") else (0.3, 0.3)
        ep["finale"] = True
    scenes = [ROOT / "scenes" / f"scene{i}.png" for i in range(1, len(ep["scenes"]) + 1)]  # exactly the episode's scenes, never stale extras
    assert all(x.exists() for x in scenes), "missing scene image"
    if LOOP_REUSE and len(scenes) > 2 and not ep.get("standalone"):  # story slots: the last scene gets its own image showing the resolution (Sherif 2026-12-05)
        scenes[-1] = scenes[0]  # loop: the last shot is the opening shot again (same composition as frame 1)
    n = len(scenes)
    # Retention: scene 1 is SHORTER with a fast punch-in zoom - the first 3
    # seconds decide whether the viewer stays, so the opening moves fast.
    seg, seg1, fade = 6.267, 3.2, 0.3
    # The video must NEVER end before the voice: extend the last scene so the
    # final line finishes, then hold a beat with a soft fade-out.
    voice = ROOT / "voice_clean.wav"
    voice_dur = wav_duration(voice) if voice.exists() else 0.0
    durs = [seg1] + [seg] * (n - 1)
    if voice_dur and n > 1:
        # Viral Short length 28-36s: spread scenes evenly over the voice.
        target = voice_dur + tail
        rest = max(3.5, (target - seg1 + (n - 1) * fade) / (n - 1))
        durs = [seg1] + [rest] * (n - 1)
    if ep.get("narrated") and voice_dur and n > 1:
        # Mystery with voiceover (Sherif 2026-12-05): each scene starts on its first spoken
        # word, so the picture matches what is being said.
        try:
            import captions as _cw
            wt = _cw.aligned_word_times(ep, voice, voice_dur)
            starts, before = [0.0], 0
            for sc in ep["scenes"][:-1]:
                before += len([w for w in (_cw.STRIP.sub("", x) for x in (sc.get("narration") or "").split()) if w])
                starts.append(max(starts[-1] + 1.4, wt[before][1] - 0.15) if before < len(wt) else starts[-1] + 1.4)
            total_t = voice_dur + tail
            durs = [(starts[k + 1] - starts[k]) + fade for k in range(n - 1)] + [max(1.6, total_t - starts[-1])]
            ep["scene_starts_s"] = [round(x, 2) for x in starts]
        except Exception as e:
            print("narrated scene timing failed, even spread:", e)
    base = sum(durs) - (n - 1) * fade
    last_extra = max(0.0, voice_dur + tail - base)  # outro hold (1.2s default, 0.35s with tight_cut)
    # Long slot duration governor (Sherif 2026-12-07): the two-part mystery must land at 40-45s.
    # The beats themselves are lengthened by the script (longer lines, calmer read); this only
    # tops up a short cut by holding the final picture, and trims an over-long tail.
    if _mode.is_long():
        _total = base + last_extra
        if _total < 40.0:
            last_extra += (41.0 - _total)
        elif _total > 45.0:
            last_extra = max(0.0, last_extra - (_total - 45.0))
    # main 2026-12-13: the top-up used to land entirely on the last shot, which is how the 18Z
    # episode ended with one 14s held beat that read as a frozen frame. Spread it over every
    # shot so no single shot grows long; the total length is unchanged.
    if last_extra > 0 and n:
        _share = last_extra / n
        durs = [x + _share for x in durs]
        last_extra = 0.0
        base = sum(durs) - (n - 1) * fade  # the top-up now lives inside the shots, so the total,
                                           # every crossfade offset and the end card come from the
                                           # new durations, not the old base
    # main 2026-12-17: record where each scene sits in the finished video, so the thumbnail can
    # take a real frame from it instead of the raw still. The still is what the image model drew;
    # the video is what a viewer sees, cropped to 9:16 and zoomed in, and the two do not show the
    # same thing - the 17:00 Short's thumbnail carried a crocodile that is in no video frame.
    if not isinstance(ep.get("scene_starts_s"), list):
        _st, _acc = [], 0.0
        for i in range(n):
            _st.append(round(_acc, 3))
            _acc += durs[i] - (fade if i < n - 1 else 0.0)
        ep["scene_starts_s"] = _st
    _d = list(durs)
    _d[-1] = _d[-1] + last_extra
    ep["scene_durs_s"] = [round(x, 3) for x in _d]
    ep["scene_fade"] = fade  # the thumbnail needs the crossfade length: it is the first moment a
                             # scene is fully itself, and the caption is on screen by then
    scene_motion = []
    # main 2026-12-21: the 17:00 Short was five scenes cut into two visible pieces in 17.8s and
    # read as a still picture. Sherif asked for at least six shots in a Short, and for more shots
    # over a perfectly consistent look if the two ever compete. The top-up cuts the SAME stills
    # sooner - no extra image is drawn, so it costs nothing and cannot delay the slot.
    _piece_d = [durs[i - 1] + (last_extra if i == n else 0.0) for i in range(1, n + 1)]
    _piece_hold = [bool((ep["scenes"][i - 1] or {}).get("hold")) if i - 1 < len(ep["scenes"]) else False
                   for i in range(1, n + 1)]
    _ks = piece_counts(_piece_d, _piece_hold, long_slot=_mode.is_long())
    if sum(_ks) > sum(shot_count(_piece_d[i], _piece_hold[i], i == 0) for i in range(n)):
        print(f"shots: {n} scene(s) cut into {sum(_ks)} pieces (minimum {MIN_SHOTS} for a Short)",
              flush=True)
    for i, img in enumerate(scenes, 1):
        d = durs[i - 1] + (last_extra if i == n else 0.0)
        total_frames = int(round(d * 30)) + 1
        # Quick cuts: a hard cut every ~2-3s inside each scene (same image, alternating
        # zoom-in and side pan), so the picture keeps moving like a viral Short.
        _sc = ep["scenes"][i - 1] if i - 1 < len(ep["scenes"]) else {}
        _hold = bool(_sc.get("hold")) and not _mode.is_long()
        _hold_second = _hold and i >= 2 and bool(ep["scenes"][i - 2].get("hold")) and not ep["scenes"][i - 2].get("_second")
        k = _ks[i - 1]

        cuts = [int(total_frames * j / k) for j in range(k + 1)]
        chains, labels, first_motion = [], [], None
        for j in range(k):
            fr = max(8, cuts[j + 1] - cuts[j])
            m = shot_motion(ep, i, j, k, fr, _hold, _hold_second)
            if j == 0:
                first_motion = dict(m)  # shot 0 is the scene's first fully-visible moment
            fxs = ""
            if m.get("shake"):  # shake that dies out in ~1s + a white flash on the reveal
                fxs = (",scale=1123:1996,crop=1080:1920:x='21+22*exp(-4*t)*sin(70*t)':y='38+22*exp(-4*t)*cos(57*t)'"
                       ",fade=t=in:st=0:d=0.12:color=white")
            chains.append(f"[s{j}]{zoompan_of(m, fr)}:d={fr}:s=1080x1920:fps=30{fxs},format=yuv420p,setsar=1[c{j}]")
            labels.append(f"[c{j}]")
        fc = (f"[0:v]scale=3840:3840:force_original_aspect_ratio=increase,crop=2160:3840,split={k}"
              + "".join(f"[s{j}]" for j in range(k)) + ";" + ";".join(chains) + ";"
              + "".join(labels) + f"concat=n={k}:v=1:a=0[v]")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(img), "-filter_complex", fc, "-map", "[v]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", str(ROOT / f"seg{i}.mp4")], check=True)
        scene_motion.append(first_motion or {})
    ep["scene_motion"] = scene_motion  # per scene: shot 0's zoom, pan and shake, for the thumbnail
    ep["motion_style"] = "v3_long_cuts_pan" if _mode.is_long() else "v2_cuts_pan_sfx"
    # Crossfade chain. The last segment's extra length only extends the tail.
    total = base + last_extra
    fx, prev, off = [], "0:v", 0.0
    for i in range(1, n):
        off += durs[i - 1] - fade
        out = f"x{i}"
        fx.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={fade}:offset={off:.3f}[{out}]")
        prev = out
    cap_events = None
    ep["caption_style"] = "v1_sentence"
    try:
        cap_mode = json.loads((ROOT / "config.json").read_text()).get("captions", "sentence")
    except Exception:
        cap_mode = "sentence"
    if ep.get("narrated"):
        cap_mode = "karaoke"  # words highlighted in step with the voice, 3 at a time
    if ep.get("silent"):
        # Silent episode: the captions carry the story, ONE WHOLE SENTENCE per scene (main
        # 2026-12-23). They used to be split into 3-word chunks, which published the sentence
        # "أثر حبل نباتي طويل يتدلى بالمياه" as two fragments that read as nonsense.
        import captions as _cap_s
        cap_events = _cap_s.scene_line_events(
            ep, durs, fade, until=(voice_dur + 0.2) if endq else None, endq=endq or "")
        cap_mode = "scene_silent"
        ep["caption_style"] = "v6_scene_sentence"
    if voice_dur and cap_mode in ("karaoke", "sentence_timed"):
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).parent))
            import captions
            if cap_mode == "karaoke":
                if ep.get("narrated"):
                    # main 2026-12-23, from the 18Z review: one word at a time left the viewer
                    # reading pieces ("مين يقدر يدخل جوّه الفرن المولع"). The long shows its line
                    # as a whole sentence per scene, the same rule as the silent Short.
                    cap_events = captions.scene_line_events(
                        ep, durs, fade, until=(voice_dur + 0.2) if endq else None,
                        endq=(endq or ""))
                    ep["caption_style"] = "v7_scene_sentence_long"
                else:
                    cap_events = captions.build_events(ep, voice, voice_dur)
                    nwords = sum(len(x) for x in captions.sentences(ep))
                    if not cap_events or len(cap_events) < nwords:
                        raise RuntimeError(f"caption events {len(cap_events)} < words {nwords}")
                    ep["caption_style"] = "v2_karaoke_3w"
            else:
                cap_events, sb = captions.sentence_events(ep, voice, voice_dur)
                if not cap_events:
                    raise RuntimeError("no caption events")
                ep["caption_style"] = "v3_sentence_timed"
                ep["caption_sentence_starts"] = [round(x[1], 2) for x in sb]
        except Exception as e:  # never lose the episode over captions: old sentence captions
            print("timed captions failed, using per-scene sentence captions:", e)
            cap_events = None
            ep["caption_style"] = "v1_sentence"
    end_events = []
    question_window, teaser_window = closing_card_windows(total, voice_dur, ep.get("part_no") == 1, _mode.is_long())
    if endq and question_window:
        try:
            import captions as _cap
            # main 2026-12-27: the silent slot dropped the English line, so the 09Z Short's end
            # card was Arabic only while the narrated long before it carried both. The card shows
            # the question in both languages on every slot.
            end_events = _cap.end_card_events(endq, (ep.get("end_question_en") or "").strip(),
                                              *question_window)
        except Exception as e:
            print("end card skipped:", e)
    if endq:
        # main 2027-01-02: the card went missing for five episodes while every build looked
        # fine. It is checked here, before the video is assembled, and a build that would
        # publish without it stops instead of shipping quietly.
        if not end_events:
            print(f"::error title=end card missing::no question card was built for this episode "
                  f"(window {question_window}, question {endq!r})")
            raise SystemExit("end card missing: refusing to assemble a video without it")
        print(f"end card: {len(end_events)} events over {question_window}", flush=True)
    if endq:
        # main 2027-01-02: the card went missing for four episodes while every build looked fine.
        # It is checked here, before the video is assembled, and a build that would publish
        # without it stops instead of shipping quietly.
        if not end_events:
            print(f"::error title=end card missing::no question card was built for this episode "
                  f"(window {question_window}, question {endq!r})")
            raise SystemExit("end card missing: refusing to assemble a video without it")
        print(f"end card: {len(end_events)} events over {question_window}", flush=True)
    if endq and teaser_window:
        # Gold PART 2 end card (reel analysis, Sherif 2026-12-05): dim the frame, gold "PART 2".
        g0, g1 = map(ts, teaser_window)
        end_events = list(end_events or [])
        end_events.append(f"Dialogue: 3,{g0},{g1},PartCard,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H000000&\\1a&H70&\\bord0\\p1}}m 0 0 l 1080 0 1080 1920 0 1920{{\\p0}}")
        end_events.append(f"Dialogue: 4,{g0},{g1},PartCard,,0,0,0,,{{\\an5\\pos(540,900)\\fad(200,0)}}PART 2")
        end_events.append(f"Dialogue: 4,{g0},{g1},PartCardAr,,0,0,0,,{{\\an5\\pos(540,1060)\\fad(300,0)}}{{\\rtl}}الجزء التاني")
    subs = build_ass(ep, durs, fade, cap_events, end_events)
    _fv = f",fade=t=out:st={total - FADE_V:.2f}:d={FADE_V}" if FADE_V > 0 else ""
    fx.append(f"[{prev}]subtitles={subs}:fontsdir={FONTDIR}{_fv}[vout]")
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for i in range(1, n + 1):
        cmd += ["-i", str(ROOT / f"seg{i}.mp4")]
    if (ROOT / "voice_clean.wav").exists():
        cmd += ["-i", str(ROOT / "voice_clean.wav")]
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        import music as music_lib
        music, ep["music"] = music_lib.pick(int(ep.get("part", 0)) + (3 if os.environ.get("ARC_DIR") == "arc2" else 0))
        if music is not None and music.exists():
            cmd += ["-stream_loop", "-1", "-i", str(music)]
            # Short synthesized impact right at the shock beat (if the script marked one).
            beat = None
            try:
                import captions, sfx
                beat = captions.beat_time(ep, voice, voice_dur)
                if ep.get("silent") and beat is None:
                    beat = 0.35  # impact on the surprise in the first second
                if beat is not None:
                    sfx.make(ROOT / "sfx_hit.wav")
                    cmd += ["-i", str(ROOT / "sfx_hit.wav")]
                    if OPEN_SFX:
                        cmd += ["-i", str(ROOT / "sfx_hit.wav")]
            except Exception as e:
                print("sfx skipped:", e)
                beat = None
            mix_sfx = ""
            last = "[vo2][mduck]amix=inputs=2:duration=longest:normalize=0:weights=1 1[mx]"  # music keeps playing to the very end (no silent tail)
            if beat is not None:
                ms = max(0, int((beat - (0.04 if ep.get("narrated") else 0.3)) * 1000))
                last += f";[{n+2}:a]adelay={ms}|{ms},volume=0.4[sx];[mx][sx]amix=inputs=2:duration=first:normalize=0:weights=1 1[mx2]"
                mx = "[mx2]"
                ep["sfx_at_s"] = round(beat, 2)
                if OPEN_SFX:
                    # Impact at the very start (first frame), same synthesized hit.
                    last += f";[{n+3}:a]atrim=start=0.22,asetpts=PTS-STARTPTS,volume=0.35[so];[mx2][so]amix=inputs=2:duration=first:normalize=0:weights=1 1[mx3]"
                    mx = "[mx3]"
                    ep["opening_sfx"] = True
            else:
                mx = "[mx]"
            # Music ducks under the voice (sidechain), lower base level than the
            # old constant 0.05 mix; music comes back up in the pauses.
            old_mix = _C.get("music_mix") == "old"  # fallback: the previously tested quieter mix
            MIX_VOL, MIX_THR, MIX_RATIO = (0.062, 0.02, 10) if old_mix else (0.22, 0.03, 3)
            if ep.get("silent"):
                MIX_VOL = 0.5  # no voice to sit under: the music carries the episode
            gap = ""
            if MUSIC_GAP and beat is not None and beat > 1.5:
                gap = f",volume=0:enable='between(t,{beat-0.7:.2f},{beat-0.1:.2f})'"  # silence beat before the tension moment
                ep["music_gap"] = True
            cmd += ["-filter_complex", ";".join(fx) + f";[{n}:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[vo1x][vo2];[vo1x]anull[vo1];[{n+1}:a]aresample=44100,aformat=channel_layouts=stereo,volume={MIX_VOL}{gap}[mus];"
                    f"[mus][vo1]sidechaincompress=threshold={MIX_THR}:ratio={MIX_RATIO}:attack=15:release=400:makeup=1[mduck];"
                    f"{last};{mx}apad,atrim=0:{total:.2f},afade=t=out:st={total - FADE_A:.2f}:d={FADE_A},loudnorm=I=-14:TP=-1.5[aout]",
                    "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.2f}"]
        else:
            cmd += ["-filter_complex", ";".join(fx) + f";[{n}:a]apad,atrim=0:{total:.2f},afade=t=out:st={total - FADE_A:.2f}:d={FADE_A},loudnorm=I=-14:TP=-1.5[aout]",
                    "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.2f}"]
    else:
        cmd += ["-filter_complex", ";".join(fx), "-map", "[vout]"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(ROOT / "episode_final.mp4")]
    subprocess.run(cmd, check=True)
    if TAIL < 1.0: ep["tight_cut"] = True
    if NO_TOP_HOOK: ep["no_top_hook"] = True
    if LOOP_END: ep["loop_end"] = True
    if LOOP_REUSE: ep["loop_reuse_first"] = True
    ep["duration_s"] = round(total, 1)
    # main 2026-12-15: length is the one defect that cannot be fixed after publishing. The 18Z
    # episode shipped at 461s against a 40-45s format because the voice came back at 457.6s and
    # every scene stretched to fit it. The static check noticed and published anyway, because a
    # flag is the right answer for a rough edge and the wrong one for eleven times the format.
    # This is a hard stop, before upload, on the slot's own target.
    _target = slot_target(ep)
    if total > _target * 1.6:
        (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
        raise SystemExit(
            f"LENGTH STOP: the finished video is {total:.1f}s against a {_target:.0f}s slot "
            f"(limit {_target * 1.6:.0f}s). Not uploading: a wrong length cannot be fixed after "
            "publish. Check the voice: gen_voice prints its own length band before this point.")
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
    st_path = ROOT / os.environ.get("STORY_STATE", "story_state.json")
    if st_path.exists():
        st = json.loads(st_path.read_text())
        st["last_duration_s"] = ep["duration_s"]
        st["last_story_type"] = ep.get("story_type")
        # Recorded so the review agent can correlate retention with hook style.
        st["last_hook_style"] = ep.get("hook_style")
        st_path.write_text(json.dumps(st, ensure_ascii=False, indent=2))
    print("built", ROOT / "episode_final.mp4", f"({total:.1f}s)")

BURN_STRIP = re.compile(
    "["
    "\U0001F000-\U0001FAFF"   # emoji, pictographs, symbols
    "\U00002600-\U000027BF"   # misc symbols, dingbats
    "\U0001F1E6-\U0001F1FF"   # regional flags
    "\U00002B00-\U00002BFF"   # arrows and stars used as icons
    "\U0000FE00-\U0000FE0F"   # variation selectors
    "\U0000200D"              # zero width joiner
    "\U000020E3"              # combining keycap
    "]+")


def burnable(text: str) -> str:
    """Drop what the caption font cannot draw (main 2026-12-24).

    Tonight's end card burned 🐾 as an empty box in both lines: libass has no glyph for it in the
    episode's font, and a tofu box on the last frame reads as a broken video. Emoji stay in the
    YouTube description and the title; the frame carries words only.
    """
    out = BURN_STRIP.sub("", text or "")
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def burnable_line(line: str) -> str:
    """One .ass line with its Text field cleaned. The Text field is last and may hold commas."""
    if not line.startswith("Dialogue:"):
        return line
    parts = line.split(",", 9)
    if len(parts) != 10:
        return line
    parts[9] = burnable(parts[9])
    return ",".join(parts)


def build_ass(ep, durs, fade, cap_events=None, end_events=None) -> str:
    lines = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "WrapStyle: 0", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
             f"Style: Default,{STYLE}", f"Style: Hook,{HOOK_STYLE}", f"Style: {CAP_STYLE}", f"Style: {CAP_EN_STYLE}", f"Style: {CAPLINE_AR_STYLE}", f"Style: {CAPLINE_EN_STYLE}", f"Style: {CAPBIG_STYLE}", f"Style: {CAPONE_STYLE}", f"Style: {PARTCARD_STYLE}", f"Style: {PARTCARDAR_STYLE}", "",
             "[Events]",
             "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    hook = ep.get("hook_text")
    if hook and not NO_TOP_HOOK:
        # On screen from frame 0 through the punch-in (the 3-second decision window).
        lines.append(f"Dialogue: 1,{ts(0.0)},{ts(2.60)},Hook,,0,0,0,,{hook}")
    if cap_events:
        lines.extend(cap_events)
    if end_events:
        lines.extend(end_events)
    start = 0.0
    for i, s in enumerate([] if cap_events else ep["scenes"]):
        end = start + durs[i] - (fade if i < len(durs) - 1 else 0.0)
        ar = (s.get("narration") or s.get("caption") or "").strip()
        en = (s.get("narration_en") or s.get("caption_en") or "").strip()
        try:
            import captions as _c
            lay = _c.layout(ar, en)
        except Exception:
            lay = {"ar": [(ar, 240)], "en": [(en, 150)] if en else []}
        for line, y in lay["ar"]:
            lines.append(f"Dialogue: 0,{ts(start + 0.25)},{ts(end - 0.25)},CapLineAr,,0,0,0,,{{\\an2\\pos(540,{y})}}{line}")
        for line, y in lay["en"]:
            lines.append(f"Dialogue: 1,{ts(start + 0.25)},{ts(end - 0.25)},CapLineEn,,0,0,0,,{{\\an2\\pos(540,{y})}}{line}")
        start = end  # next scene starts where this one's crossfade ends
    p = ROOT / "episode.ass"
    lines = [burnable_line(ln) for ln in lines]
    p.write_text("\n".join(lines))
    return str(p)

if __name__ == "__main__":
    sys.exit(main())
