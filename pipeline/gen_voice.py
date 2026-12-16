"""Narration via Gemini TTS free tier.

Free tier (Nov 2026): 10 requests/day per TTS model, 3 RPM, 10K TPM.
flash-tts / flash-lite-tts / 2.5-flash-preview-tts have SEPARATE daily
buckets, so we batch the WHOLE episode into ONE request and split the
returned WAV at silence into per-scene lines.
Free-tier content is used by Google to improve its products; our content is
original fiction, no personal data.
"""
import base64, json, os, pathlib, subprocess, sys, time, urllib.request

API_KEY = os.environ["GEMINI_API_KEY"]
MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
VOICE = os.environ.get("GEMINI_TTS_VOICE", "Charon")
EDGE_VOICE = os.environ.get("EDGE_TTS_VOICE", "ar-EG-ShakirNeural")
ROOT = pathlib.Path(__file__).resolve().parent.parent


def synthesize(text: str) -> bytes:
    body = json.dumps({
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={API_KEY}",
        data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.load(r)
    return base64.b64decode(out["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])


def synthesize_dialogue(lines) -> bytes:
    """Gemini multi-speaker TTS (max 2 speakers): Basbusa and Ghorab, each with their own voice."""
    voices = {"Basbusa": os.environ.get("BASBUSA_VOICE", "Leda"), "Ghorab": os.environ.get("GHORAB_VOICE", VOICE)}
    text = ("اقرأ هذا الحوار كحكاية لغز مشوقة، كل شخصية بصوتها، إيقاع هادي وواضح بدون عجلة، "
            "وقفة محسوسة بين كل سطر، توتر يزيد، وقفة قصيرة قبل الكشف، وابدأ فوراً بدون مقدمة:\n"
            + "\n".join(f"{sp}: {t}" for sp, t in lines))
    body = json.dumps({
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
                {"speaker": sp, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}
                for sp, v in voices.items()]}},
        },
    }).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={API_KEY}",
        data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.load(r)
    return base64.b64decode(out["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])


VOICE_TARGET_S = 41.0
VOICE_LO_S, VOICE_HI_S = 34.0, 44.0


def tempo_for(d0: float):
    """The atempo that brings a long-slot voice back to about 41s, or None if it is already in band.

    Kept as a pure function so the numbers are testable without running ffmpeg."""
    if d0 <= VOICE_HI_S and d0 >= VOICE_LO_S:
        return None
    return d0 / VOICE_TARGET_S


def voice_band(words: int):
    """(expected, low, high) seconds of voice for this many spoken words.

    The expressive voice runs about 1.85 words/s. The band is wide on purpose - a dramatic
    line can run long - but it cannot stretch to eleven times the script, which is what
    457.6s of voice was for a 85-word episode on 2026-12-15."""
    expected = max(1.0, (words or 0) / 1.85)
    return expected, max(25.0, expected * 0.55), min(90.0, expected * 1.6)


def main() -> None:
    ep = json.loads((ROOT / "episode.json").read_text())
    beat = ep.get("beat_scene")  # 1-based scene holding the shock/twist beat
    lines = []
    for i, sc in enumerate(ep["scenes"], 1):
        # A short dramatic beat right before the shock line (TTS honors "..." and line breaks).
        lines.append(sc["narration"])
    full = "\n".join(lines)
    suspense = ("اقرأ كحكوتي لغز مشوق بصوت منخفض متوتر، ابدأ فوراً بأول جملة، إيقاع سريع، "
                "وقفة قصيرة قبل كل كشف، وارفع الحماس عند المفاجأة:\n")
    prefix = suspense if ep.get("narrated") else ("اقرأ بصوت فرحان ومحتفل، طاقة عيد من أول كلمة، وقفة قصيرة بين كل جملة:\n"
              if ep.get("celebration") else
              "ابدأ فوراً بأول جملة بدون أي مقدمة أو تردد، اقرأ كحكوتي بحماس عالي من أول كلمة، وقفة قصيرة بين كل جملة:\n")
    if not ep.get("narrated"):
        ep["voice_style"] = "v1_plain_original"
        ep["voice_name"] = VOICE
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import retry
    pcm = None
    try:
        # Retry Gemini TTS over a long window; leave ~15 min for images + assembly.
        dialogue = ep.get("narrated") and len({sc.get("speaker") for sc in ep["scenes"]} & {"Basbusa", "Ghorab"}) == 2
        if dialogue:
            ep["voice_style"] = "v2_dialogue_2voices"
            ep["voice_name"] = "Leda+" + VOICE
            (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
            dl = [(sc["speaker"], sc["narration"]) for sc in ep["scenes"]]
            synth = lambda: synthesize_dialogue(dl)
        else:
            synth = lambda: synthesize(prefix + full)
        pcm = None if os.environ.get("FORCE_TTS_FALLBACK") else retry.call(
            synth, "voice", reserve_s=900, cap_s=7200, spacing_s=240)
    except SystemExit:
        if os.environ.get("ALLOW_WEAK_FALLBACK") != "1":
            raise
    if pcm is not None:
        (ROOT / "voice_full.pcm").write_bytes(pcm)
        # Gemini returns raw 24kHz s16le mono PCM; wrap then split at silence.
        subprocess.run(["ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1",
                        "-i", "voice_full.pcm", "voice_full.wav"], cwd=ROOT, check=True)
    else:
        # Only with ALLOW_WEAK_FALLBACK=1 (off in the schedule): edge-tts ar-EG.
        print("ALLOW_WEAK_FALLBACK=1: edge-tts (ar-EG)")
        subprocess.run([sys.executable, "-m", "edge_tts", "--voice", EDGE_VOICE, "--rate=+8%",
                        "--text", full, "--write-media", "voice_edge.mp3"], cwd=ROOT, check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "voice_edge.mp3", "-ar", "24000", "-ac", "1",
                        "voice_full.wav"], cwd=ROOT, check=True)
        ep["voice"] = "edge-tts:" + EDGE_VOICE
        (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
    # Retention: trim LEADING silence too, so the first word lands at ~0s
    # (viewers decide in the first 3 seconds), then collapse long inner pauses.
    subprocess.run(["ffmpeg", "-y", "-i", "voice_full.wav", "-af",
                    "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,"
                    "silenceremove=stop_periods=-1:stop_duration=0.45:stop_threshold=-38dB",
                    "voice_clean.wav"], cwd=ROOT, check=True)
    # Length control: the expressive voice runs ~1.85 words/s. If the clean voice is
    # longer than 34.5s, time-stretch it (pitch kept) by at most 1.06x so the Short
    # lands at 28-36s. Celebrations are exempt.
    def dur(path):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, cwd=ROOT)
        return float(r.stdout.strip())
    if ep.get("narrated") and isinstance(ep.get("beat_scene"), int) and 2 <= ep["beat_scene"] <= len(ep["scenes"]):
        # Silence before the twist (reel analysis): 0.7s of nothing, then the twist line and the hit.
        try:
            import captions as _cp
            d_pre = dur(ROOT / "voice_clean.wav")
            wt = _cp.word_times(ep, str(ROOT / "voice_clean.wav"), d_pre)
            nb = sum(len([w for w in (_cp.STRIP.sub("", x) for x in (sc.get("narration") or "").split()) if w])
                     for sc in ep["scenes"][:ep["beat_scene"] - 1])
            t_cut = max(0.5, wt[nb][1] - 0.08)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "voice_clean.wav", "-f", "lavfi", "-t", "0.7",
                            "-i", "anullsrc=r=24000:cl=mono", "-filter_complex",
                            f"[0:a]atrim=0:{t_cut:.3f},asetpts=PTS-STARTPTS[a];[0:a]atrim={t_cut:.3f},asetpts=PTS-STARTPTS[b];"
                            "[a][1:a][b]concat=n=3:v=0:a=1[o]", "-map", "[o]", "voice_gap.wav"], cwd=ROOT, check=True)
            (ROOT / "voice_gap.wav").replace(ROOT / "voice_clean.wav")
            ep["twist_silence_s"] = 0.7
            print(f"twist silence inserted at {t_cut:.2f}s")
        except Exception as e:
            print("twist silence skipped:", e)
    d0 = dur(ROOT / "voice_clean.wav")
    tempo = 1.0
    # Final video is voice + ~0.4s; accepted band 18-35s final (voice 17.6-34.6s).
    # Sherif's rule 2026-12-03: continuity beats strict review - an empty slot costs more
    # than a short episode, so length alone never aborts a build (only logged).
    # Pitch-preserving atempo, bounded to 0.95-1.15 so the voice stays natural.
    # Out of bounds: leave the voice alone and let the format issue below flag it.
    if ep.get("narrated"):
        # Long mystery: target about 40s of voice (band 34-44); never aborts the slot.
        # main 2026-12-16: the window was 0.9-1.2, and the 18Z voice came back at 49.4s, which
        # needed 1.205 - outside it by a hair. So nothing normalised, the video shipped at 53s
        # against a 40-45s format, and the finished-length stop (1.6x) had no reason to fire.
        # Widened to 1.25, which is a mild, natural speedup and covers a voice up to 51s.
        want = tempo_for(d0)
        if want is not None and 0.85 <= want <= 1.25:
            tempo = want
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "voice_clean.wav", "-af", f"atempo={tempo:.3f}", "voice_fast.wav"],
                           cwd=ROOT, check=True)
            (ROOT / "voice_fast.wav").replace(ROOT / "voice_clean.wav")
        ep["voice_tempo"] = round(tempo, 3)
        ep["voice_s"] = round(dur(ROOT / "voice_clean.wav"), 1)
        (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
        print("narrated voice ready:", ep["voice_s"], "s")
        # main 2026-12-15: this branch used to RETURN here with no band at all. On 18Z that night
        # the voice came back at 457.6s for a script of about 85 words, every scene stretched to
        # fit it, and the episode published at 7:41. Compare the voice against what the script
        # itself should take, not against a fixed number, and stop before assembly.
        words = sum(len([w for w in ((sc.get("narration") or "").split()) if w])
                    for sc in ep.get("scenes") or [])
        expected, low, high = voice_band(words)
        if not low <= ep["voice_s"] <= high:
            raise SystemExit(
                f"VOICE LENGTH STOP: {ep['voice_s']}s of voice for {words} spoken words "
                f"(expected about {expected:.0f}s, band {low:.0f}-{high:.0f}s). Not assembling: "
                "the finished video would be the wrong length for its slot and that cannot be "
                "fixed after publishing.")
        return
    if not ep.get("celebration"):
        want = None
        if d0 > 34.6:
            want = d0 / 34.0
        elif d0 < 17.6:
            want = d0 / 18.5
        if want is not None and 0.95 <= want <= 1.15:
            tempo = want
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "voice_clean.wav", "-af", f"atempo={tempo:.3f}", "voice_fast.wav"],
                           cwd=ROOT, check=True)
            (ROOT / "voice_fast.wav").replace(ROOT / "voice_clean.wav")
            print(f"voice {d0:.1f}s outside window: atempo {tempo:.3f} -> {dur(ROOT / 'voice_clean.wav'):.1f}s")
        elif want is not None:
            print(f"voice {d0:.1f}s needs atempo {want:.3f}, outside 0.95-1.15: not corrected")
    ep["voice_tempo"] = round(tempo, 3)
    ep["voice_s"] = round(dur(ROOT / "voice_clean.wav"), 1)
    if not 18 <= ep["voice_s"] + 0.4 <= 35:
        ep.setdefault("format_issues", []).append(f"voice is {ep['voice_s']}s, final video would be about {ep['voice_s'] + 0.4:.1f}s; band 18-35s")
        if not ep.get("celebration"):
            (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
            raise SystemExit(f"voice {ep['voice_s']}s is outside the 18-35s band after atempo; build aborted, slot stays empty")
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2))
    print("voice ready:", ROOT / "voice_clean.wav")


if __name__ == "__main__":
    sys.exit(main())
