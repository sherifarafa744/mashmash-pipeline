"""Word-by-word (karaoke) captions: 3-4 word chunks, big, the spoken word highlighted.

Word timing: the voice is one WAV (no per-word timestamps from TTS), so we find
the sentence pauses with ffmpeg silencedetect and spread each sentence's words
over its speech span by letter count. Arabic is laid out by libass (RTL +
shaping); trailing '!' and other punctuation are dropped (they flip to the
wrong side under bidi) and only '؟' is kept, followed by a RLM mark.
"""
import re, subprocess

HI = "&H0000D7FF"   # highlight: yellow (BGR)
LO = "&H00FFFFFF"   # normal: white
RLM = "\u200f"
STRIP = re.compile(r"[!،,.…:;\"'«»()\-–—]+")


def ts(sec: float) -> str:
    sec = max(0.0, sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


# Bilingual caption layout (Sherif 2026-12-03: no overlapping text on any frame,
# nothing in the bottom UI zone). We wrap the lines ourselves and place each line in
# its own event at an explicit \pos, so two lines can never collide no matter how
# libass would have wrapped them. Arabic on top (unchanged style), English under it,
# smaller and dimmer.
AR_FS, AR_LH = 92, 112
EN_FS, EN_LH = 56, 70
MAX_AR = 30      # characters per Arabic line at 92px on a 960px usable width
MAX_EN = 34      # characters per English line at 56px
BLOCK_BOTTOM = 1590   # y of the block's lowest line: 330px above the frame bottom
GAP = 24         # gap between the Arabic block and the English block


def wrap_lines(text: str, maxc: int) -> list:
    words = [w for w in (text or "").split() if w]
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if not cur or len(cand) <= maxc:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def layout(ar: str, en: str) -> dict:
    """Line breakdown and bottom-anchored y positions for one caption sentence."""
    ar_lines = wrap_lines(ar, MAX_AR)
    en_lines = wrap_lines(en, MAX_EN) if en else []
    y = BLOCK_BOTTOM
    en_ys = []
    for _ in reversed(en_lines):
        en_ys.append(y)
        y -= EN_LH
    if en_lines:
        y -= GAP
    ar_ys = []
    for _ in reversed(ar_lines):
        ar_ys.append(y)
        y -= AR_LH
    return {"ar": list(zip(ar_lines, reversed(ar_ys))),
            "en": list(zip(en_lines, reversed(en_ys))),
            "top": y, "height": BLOCK_BOTTOM - y}


def sentences(ep) -> list:
    out = []
    for sc in ep["scenes"]:
        for part in re.split(r"(?<=[.!؟?!…])\s+", sc["narration"].strip()):
            words = [w for w in (STRIP.sub("", x) for x in part.split()) if w]
            if words:
                out.append(words)
    return out


def en_sentences(ep) -> list:
    """English caption lines aligned 1:1 with the Arabic caption sentences (sentences()).
    Each scene carries narration_en, a short English translation with (ideally) the same
    sentence count; when the count differs, the English text is split into the right
    number of chunks by word count, proportional to the Arabic sentence lengths."""
    out = []
    for sc in ep["scenes"]:
        ar = [p for p in re.split(r"(?<=[.!؟?!…])\s+", sc["narration"].strip()) if p.strip()]
        en_txt = (sc.get("narration_en") or "").strip()
        if not en_txt:
            out.extend([""] * len(ar))
            continue
        en = [p.strip() for p in re.split(r"(?<=[.!?])\s+", en_txt) if p.strip()]
        if len(en) == len(ar):
            out.extend(en)
            continue
        words = en_txt.split()
        ar_lens = [max(1, len(a.replace(" ", ""))) for a in ar]
        tot_l = sum(ar_lens) or 1
        i = 0
        for k, al in enumerate(ar_lens):
            if k == len(ar) - 1:
                n = len(words) - i
            else:
                n = round(len(words) * al / tot_l)
                n = max(1, min(n, len(words) - i - (len(ar) - 1 - k))) if i < len(words) else 0
            out.append(" ".join(words[i:i + n]))
            i += n
    return out


def speech_span(wav, dur):
    """(speech_start, speech_end, [(pause_start, pause_end), ...]) from silencedetect."""
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.12",
                        "-f", "null", "-"], capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    pauses = list(zip(starts, ends + [dur] * (len(starts) - len(ends))))
    s0, e1 = 0.0, dur
    if pauses and pauses[0][0] <= 0.05:
        s0 = pauses.pop(0)[1]
    if pauses and pauses[-1][1] >= dur - 0.05:
        e1 = pauses.pop()[0]
    return s0, e1, pauses


def word_times(ep, wav, dur, sentence_bounds_out=None):
    sents = sentences(ep)
    s0, e1, pauses = speech_span(wav, dur)
    need = len(sents) - 1
    if need > 0 and len(pauses) >= need:
        # Choose the pause that really separates each pair of sentences. The old code took
        # the longest pauses, which picked comma pauses inside long sentences and left the
        # captions up to ~7 s out of step with the voice. Instead: predict each boundary
        # from cumulative letter counts, then snap to the nearest real pause (long pauses
        # preferred) within a tolerance, left to right.
        letters = [len("".join(x)) for x in sents]
        total_l = sum(letters) or 1
        span = max(e1 - s0, 0.1)
        tol = max(1.5, 0.12 * span)
        cut, cum, last_end = [], 0, s0
        for k in range(need):
            cum += letters[k]
            exp = s0 + span * cum / total_l
            best, best_sc = None, None
            for pz in pauses:
                if pz[0] < last_end or pz in cut:
                    continue
                mid = (pz[0] + pz[1]) / 2
                dist = abs(mid - exp)
                if dist > tol:
                    continue
                sc = (pz[1] - pz[0]) - 0.35 * dist
                if best_sc is None or sc > best_sc:
                    best, best_sc = pz, sc
            if best is None:
                best = (exp - 0.02, exp + 0.02)  # no pause near the prediction: trust the estimate
            cut.append(best); last_end = best[1]
        bounds, a = [], s0
        for pz in cut:
            bounds.append((a, pz[0])); a = pz[1]
        bounds.append((a, e1))
    else:
        # fall back: spread all sentences over the speech span by letter count
        tot = sum(len("".join(s)) for s in sents) or 1
        bounds, a = [], s0
        for s in sents:
            d = (e1 - s0) * len("".join(s)) / tot
            bounds.append((a, a + d)); a += d
    if sentence_bounds_out is not None:
        sentence_bounds_out.extend((w, a, b) for w, (a, b) in zip(sents, bounds))
    out = []  # (word, start, end)
    for words, (a, b) in zip(sents, bounds):
        tot = sum(len(w) + 1 for w in words)
        t = a
        for w in words:
            d = (b - a) * (len(w) + 1) / tot
            out.append((w, t, t + d)); t += d
    return out


def build_events(ep, wav, dur, chunk=3):
    wt = word_times(ep, wav, dur)
    ev = []
    for i in range(0, len(wt), chunk):
        grp = wt[i:i + chunk]
        # avoid a lonely last word
        if len(wt) - (i + chunk) == 1:
            grp = wt[i:i + chunk + 1]
        nxt = wt[i + len(grp)][1] if i + len(grp) < len(wt) else min(dur, grp[-1][2] + 0.6)
        for k, (w, a, b) in enumerate(grp):
            end = grp[k + 1][1] if k + 1 < len(grp) else nxt
            text = " ".join((f"{{\\c{HI}&}}{x}{{\\c{LO}&}}" if j == k else x) for j, (x, _, _) in enumerate(grp))
            # RLM keeps neutral characters (spaces, tags) on the right side
            ev.append(f"Dialogue: 0,{ts(a)},{ts(end)},Cap,,0,0,0,,{RLM}{text}{RLM}")
        if i + len(grp) >= len(wt):
            break
    return ev


def beat_time(ep, wav, dur):
    """Start time (s) of the shock-beat scene's first word, or None."""
    b = ep.get("beat_scene")
    if not isinstance(b, int) or b < 2 or b > len(ep["scenes"]) or ep.get("celebration"):
        return None
    before = 0
    for sc in ep["scenes"][:b - 1]:
        before += len([w for w in (STRIP.sub("", x) for x in sc["narration"].split()) if w])
    wt = word_times(ep, wav, dur)
    return wt[before][1] if before < len(wt) else None


def scene_caption_events(ep, durs, fade: float, until: float = None) -> list:
    """Silent episodes: one caption per scene, held for that scene's window (Sherif
    2026-12-04: the captions carry the story beats, they do not narrate). Same
    bilingual layout as the spoken episodes."""
    ev = []
    start = 0.0
    for i, sc in enumerate(ep.get("scenes") or []):
        end = start + durs[i] - (fade if i < len(durs) - 1 else 0.0)
        ar = (sc.get("caption") or sc.get("narration") or "").strip()
        en = (sc.get("caption_en") or sc.get("narration_en") or "").strip()
        if until is not None:  # the comment card takes over the block at `until`
            end = min(end, until)
        lay = layout(ar, en)
        st, et = ts(start + 0.12), ts(max(start + 0.5, end - 0.08))
        for line, y in lay["ar"]:
            ev.append(f"Dialogue: 0,{st},{et},CapLineAr,,0,0,0,,{{\\an2\\pos(540,{y})}}{RLM}{line}{RLM}")
        for line, y in lay["en"]:
            ev.append(f"Dialogue: 1,{st},{et},CapLineEn,,0,0,0,,{{\\an2\\pos(540,{y})}}{line}")
        start = end
    return ev


_WH_CACHE = {}


def _whisper_words(wav):
    """Real word timing from faster-whisper (free, local). None when unavailable."""
    key = str(wav)
    if key in _WH_CACHE:
        return _WH_CACHE[key]
    out = None
    try:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            import sys
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper"], check=True, timeout=240)
        from faster_whisper import WhisperModel
        m = WhisperModel("base", device="cpu", compute_type="int8")
        segs, _ = m.transcribe(str(wav), language="ar", word_timestamps=True, vad_filter=False)
        out = [(w.start, w.end) for sg in segs for w in (sg.words or [])]
    except Exception as e:
        print("whisper alignment unavailable:", e)
    _WH_CACHE[key] = out
    return out


def aligned_word_times(ep, wav, dur):
    """(word, start, end) for every script word. Timing comes from the voice itself (faster-whisper
    word timestamps, mapped onto the script words by position); falls back to the letter-count
    estimate from word_times() when whisper is missing or hears far fewer words than the script."""
    base = word_times(ep, wav, dur)
    wt = _whisper_words(wav)
    if not wt or len(wt) < 0.6 * len(base) or len(base) == 0:
        print("word timing: pause/letter estimate (no usable whisper result)")
        return base
    n, m = len(base), len(wt)
    out = []
    for i, (w, _a, _b) in enumerate(base):
        j = min(m - 1, int(round(i * (m - 1) / max(1, n - 1))))
        a = wt[j][0]
        out.append([w, a, wt[j][1]])
    for i in range(n - 1):  # a word lasts until the next one starts (capped)
        out[i][2] = min(out[i][2] + 0.25, max(out[i][1] + 0.12, out[i + 1][1]))
    print(f"word timing: whisper ({m} heard / {n} script words)")
    return [tuple(x) for x in out]


def one_word_events(ep, wav, dur) -> list:
    """Mystery format (reel analysis): ONE word at a time, white with a black stroke, at ~77% of
    the frame height, shown while it is spoken."""
    wt = aligned_word_times(ep, wav, dur)
    ev = []
    for i, (w, a, b) in enumerate(wt):
        end = wt[i + 1][1] if i + 1 < len(wt) else min(dur, b + 0.5)
        end = min(end, a + 1.2)
        ev.append(f"Dialogue: 0,{ts(a)},{ts(max(end, a + 0.18))},CapOne,,0,0,0,,{{\\an5\\pos(540,1478)}}{RLM}{w}{RLM}")
    return ev


def chunk_caption_events(ep, durs, fade: float, until: float = None) -> list:
    """Mystery format (Sherif 2026-12-05): 1-3 BIG words at a time, centred low, ONE language
    per video (Arabic). Each scene's caption is split into chunks of at most 3 words that
    follow one another across the scene's window."""
    ev = []
    start = 0.0
    for i, sc in enumerate(ep.get("scenes") or []):
        end = start + durs[i] - (fade if i < len(durs) - 1 else 0.0)
        ar = (sc.get("caption") or "").strip()
        if until is not None:
            end = min(end, until)
        words = [STRIP.sub("", w) for w in ar.split()]
        words = [w for w in words if w]
        if ar.endswith("؟") and words:
            words[-1] += "؟"
        n_ch = max(1, -(-len(words) // 3))
        per = -(-len(words) // n_ch) if words else 1
        chunks = [" ".join(words[k:k + per]) for k in range(0, len(words), per)] or [""]
        t0, span = start + 0.1, max(0.6, end - start - 0.2)
        step = span / len(chunks)
        for k, ch in enumerate(chunks):
            if ch:
                a, b = ts(t0 + k * step), ts(t0 + (k + 1) * step - 0.03)
                ev.append(f"Dialogue: 0,{a},{b},CapBig,,0,0,0,,{{\\an2\\pos(540,1560)}}{RLM}{ch}{RLM}")
        start = end
    return ev


# main 2026-12-23: the silent Short's caption is ONE WHOLE SENTENCE per scene, shown for that
# scene's whole window. The renderer used to split each scene's sentence into 3-word chunks, so a
# caption written whole in episode.json ("أثر حبل نباتي طويل يتدلى بالمياه") published as two
# broken pieces ("أثر حبل نباتي" / "طويل يتدلى بالمياه") and read as nonsense on screen.
BIG_LH = 132          # one CapBig line of leading, so a second line never touches the first
BIG_BOTTOM = 1560     # y of the block's lowest line, the anchor chunk_caption_events used
BIG_MAX_AR = 24       # characters per line at 112px on the 1080-wide frame


# words a caption line should not end on: the sentence visibly continues, and a break there reads
# as the fragment captions this renderer replaced
BREAK_AVOID = ("في", "من", "على", "فوق", "تحت", "مع", "عند", "بين", "قبل", "بعد", "عن",
               "الى", "إلى", "عشان", "لما", "و", "أو", "او", "لكن")


def _balanced_lines(text: str, maxc: int = 26) -> list:
    """Split one caption sentence into at most two even lines.

    A plain greedy wrap left a single orphan word on the second line ("... لوح خشبي" / "ينجرف"),
    which reads as a broken caption even though the sentence is whole. The split point here is the
    one that makes the two lines closest in length; a sentence that still cannot fit two lines
    falls back to plain wrapping rather than to a split."""
    words = [w for w in (text or "").split() if w]
    if len(words) <= 1:
        return words
    if len(text) <= maxc:
        return [text]
    if len(words) < 3:
        return [text]
    best, best_key = None, None
    for k in range(2, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        # a break after a preposition or conjunction leaves a line that reads unfinished, so those
        # splits rank behind an equally balanced break at a phrase boundary
        dangling = words[k - 1].strip(".,!?،؛:") in BREAK_AVOID
        key = (max(len(a), len(b)) > maxc, dangling, abs(len(a) - len(b)))
        if best_key is None or key < best_key:
            best, best_key = [a, b], key
    lines = best or [text]
    if any(len(l) > maxc for l in lines):
        lines = wrap_lines(text, maxc)
    return lines


def _same_line(a: str, b: str) -> bool:
    """Two caption lines that say the same thing once punctuation and RLM marks are ignored."""
    def norm(t):
        return " ".join((t or "").replace("\u200f", "").split()).strip(" .،,؛:!?؟")
    return bool(norm(a)) and norm(a) == norm(b)


def scene_line_events(ep, durs, fade: float, until: float = None, endq: str = "") -> list:
    """Silent episodes: one complete caption sentence per scene, never split.

    The sentence is wrapped onto at most two lines, each line its own event at an explicit y so
    libass cannot collide them, and held from just after the scene starts to just before it ends.
    The whole sentence stays on screen for the whole beat: that is what makes the captions read
    as the story instead of as pieces of it.
    """
    ev = []
    start = 0.0
    for i, sc in enumerate(ep.get("scenes") or []):
        end = start + durs[i] - (fade if i < len(durs) - 1 else 0.0)
        ar = (sc.get("caption") or "").strip()
        if until is not None:  # the comment card takes over the block at `until`
            end = min(end, until)
        last = i == len(ep.get("scenes") or []) - 1
        # the closing question card prints the last line again a beat later: when the last caption
        # IS that question, the card carries it and the caption is not shown twice (main 2026-12-23)
        if endq and last and _same_line(ar, endq):
            start = end
            continue
        if not ar or end <= start:
            start = end
            continue
        lines = _balanced_lines(ar, BIG_MAX_AR)
        st, et = ts(start + 0.12), ts(max(start + 0.5, end - 0.08))
        ys = [BIG_BOTTOM - (len(lines) - 1 - k) * BIG_LH for k in range(len(lines))]
        for line, y in zip(lines, ys):
            if line:
                ev.append(f"Dialogue: 0,{st},{et},CapBig,,0,0,0,,{{\\an2\\pos(540,{y})}}{RLM}{line}{RLM}")
        start = end
    return ev


def end_card_events(ar: str, en: str, start: float, end: float) -> list:
    """Comment question card (Sherif 2026-12-03: ask viewers to comment). Arabic
    question with the English underneath, in the caption block position, shown AFTER
    the spoken ending has finished. Text only - the spoken ending is untouched and the
    question never points at a next part.

    A soft dark rounded plate sits behind the text block so the letters stay legible
    over any art without hiding the frame."""
    lay = layout(ar, en)
    st, et = ts(max(0.0, start)), ts(end)
    # Plate geometry from the same layout math as the lines (widest line + padding).
    widest = 0
    for line, _ in lay["ar"]:
        widest = max(widest, len(line) * 42)
    for line, _ in lay["en"]:
        widest = max(widest, len(line) * 26)
    pad_x, pad_y, rad = 46, 34, 22
    w = min(980, widest + 2 * pad_x)
    top = max(0.0, lay["top"] - pad_y)
    h = (BLOCK_BOTTOM + pad_y) - top
    x0 = 540 - w / 2
    x1, y1 = x0 + w, top + h
    path = (f"m {x0 + rad:.0f} {top:.0f} l {x1 - rad:.0f} {top:.0f} "
            f"b {x1:.0f} {top:.0f} {x1:.0f} {top + rad:.0f} {x1:.0f} {top + rad:.0f} "
            f"l {x1:.0f} {y1 - rad:.0f} "
            f"b {x1:.0f} {y1:.0f} {x1 - rad:.0f} {y1:.0f} {x1 - rad:.0f} {y1:.0f} "
            f"l {x0 + rad:.0f} {y1:.0f} "
            f"b {x0:.0f} {y1:.0f} {x0:.0f} {y1 - rad:.0f} {x0:.0f} {y1 - rad:.0f} "
            f"l {x0:.0f} {top + rad:.0f} "
            f"b {x0:.0f} {top:.0f} {x0 + rad:.0f} {top:.0f} {x0 + rad:.0f} {top:.0f}")
    ev = [f"Dialogue: 1,{st},{et},CapLineAr,,0,0,0,,"
          f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c&H000000&\\1a&H5A&\\fad(140,0)}}{path}"]
    for line, y in lay["ar"]:
        ev.append(f"Dialogue: 2,{st},{et},CapLineAr,,0,0,0,,{{\\an2\\pos(540,{y})\\fad(140,0)}}{RLM}{line}{RLM}")
    for line, y in lay["en"]:
        ev.append(f"Dialogue: 2,{st},{et},CapLineEn,,0,0,0,,{{\\an2\\pos(540,{y})\\fad(140,0)}}{line}")
    return ev


def sentence_events(ep, wav, dur):
    """One caption per spoken sentence, shown from its first word to the next sentence's
    start. Sentence starts come from the real pauses in the voice (accurate to ~0.1s),
    so there is no word-level guessing."""
    sb = []
    word_times(ep, wav, dur, sb)
    en = en_sentences(ep)
    ev = []
    for k, (words, a, b) in enumerate(sb):
        end = sb[k + 1][1] - 0.03 if k + 1 < len(sb) else min(dur, b + 0.6)
        text = " ".join(words)
        en_txt = en[k] if k < len(en) else ""
        lay = layout(text, en_txt)
        st, et = ts(max(0, a - 0.05)), ts(end)
        for line, y in lay["ar"]:
            ev.append(f"Dialogue: 0,{st},{et},CapLineAr,,0,0,0,,{{\\an2\\pos(540,{y})}}{RLM}{line}{RLM}")
        for line, y in lay["en"]:
            ev.append(f"Dialogue: 1,{st},{et},CapLineEn,,0,0,0,,{{\\an2\\pos(540,{y})}}{line}")
    return ev, sb
