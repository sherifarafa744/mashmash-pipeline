"""Silent standalone episodes (Sherif 2026-12-04): no voiceover. The picture, the
music, the sound effects and the bilingual captions carry the story.

This step replaces gen_voice.py for a silent episode: it writes a silent
voice_clean.wav of the episode's target length so the rest of the assembly
(scene timing, captions, music bed, loudness) runs on the same path, and marks
the episode as silent.

Target length 15-22s (Sherif's band for this format), inside the 18-35s gate
only where the two overlap - the silent format is deliberately shorter, so the
target is clamped to 15-22 and the length gate for silent episodes is 15-22.
"""
import json, os, pathlib, subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
MIN_S, MAX_S = 15.0, 22.0


def main() -> None:
    ep = json.loads((ROOT / "episode.json").read_text())
    n = len(ep.get("scenes") or [])
    # 5 scenes -> 16.2s, 6 -> 19.4s: scene 1 gets a beat longer so the surprise lands.
    want = 3.0 + max(1, n - 1) * 3.2
    target = min(MAX_S, max(MIN_S, want))
    import mode
    if mode.is_long():
        target = 38.0  # + 2s comment card = ~45s, 12 shots (Sherif 2026-12-05 length test)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", f"anullsrc=r=44100:cl=mono", "-t", f"{target:.2f}",
                    str(ROOT / "voice_clean.wav")], check=True)
    ep["silent"] = True
    ep["voice_s"] = 0
    ep["target_s"] = round(target, 2)
    (ROOT / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"silent episode: {n} scenes, {target:.1f}s, no voiceover")


if __name__ == "__main__":
    main()
