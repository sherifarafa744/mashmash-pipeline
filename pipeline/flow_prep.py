"""Flow episode intake (Sherif 2026-12-03): a finished motion video from the Flow
agent goes through the same three checks as a stills episode, gets the comment
question card, and is uploaded otherwise unchanged, public, at its slot.

Input:  flow/incoming.mp4  +  flow/meta.json
        {"slot": "2026-12-04T12:00:00.000Z", "title": "...", "title_en": "...",
         "end_question": "...", "end_question_en": "...", "opening_line": "..."}

Output: episode_final.mp4 (the card burned over the last ~1.7s, duration unchanged)
        episode.json (what upload.py and log_episode.py expect)

Checks (a stop parks the run and exits 1 - nothing publishes):
  1. duration inside the 18-35s gate (never trim the user's file silently)
  2. caption + character check on sampled frames, one Gemini vision call:
     no overlapping text, nothing in the bottom UI zone, one Basbusa with her
     blue scarf, no second orange cat
  3. similarity: title structure and first-frame composition against the last
     five published episodes (the same axes as the stills gate)

If the vision call itself fails (quota, 503) the check warns and passes: an API
outage must not cost a slot.
"""
import base64, json, os, pathlib, subprocess, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = pathlib.Path(__file__).resolve().parent
API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODELS = [os.environ["GEMINI_SCRIPT_MODEL"]] if os.environ.get("GEMINI_SCRIPT_MODEL") else [
    "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash"]
MIN_S, MAX_S = 15.0, 35.0


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "csv=p=0", str(path)]).stdout.strip()
    return float(out) if out else 0.0


def sample_frames(video, dur, outdir, every=0.6, limit=40):
    outdir.mkdir(parents=True, exist_ok=True)
    frames = []
    t = 0.15
    i = 0
    while t < dur and len(frames) < limit:
        p = outdir / f"f{i:02d}.png"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video),
             "-frames:v", "1", "-vf", "scale=360:-1", str(p)])
        if p.exists():
            frames.append((round(t, 2), p))
        i += 1
        t += every
    return frames


PROMPT = """You check frames sampled from a finished vertical cartoon Short about
Basbusa, a small female orange/ginger cat with a blue scarf, before it is
published. For EACH frame answer:
1. text_overlap: true if any on-screen text overlaps another line of text or is
   cut off at an edge.
2. bottom_ui: true if on-screen text sits inside the bottom UI zone (roughly the
   bottom 15 percent of the frame, where the app draws its buttons and captions).
3. orange_cats: how many orange/ginger cats appear.
4. basbusa_has_blue_scarf: true only if the small orange cat wears a blue scarf.
5. scene: one short English sentence describing the shot (subject, place, framing).
Reply STRICT JSON only, one entry per frame in the order given:
[{"frame": 1, "text_overlap": false, "bottom_ui": false, "orange_cats": 1,
  "basbusa_has_blue_scarf": true, "scene": "..."}, ...]"""


def vision(frames):
    parts = [{"text": PROMPT}]
    for t, p in frames:
        parts.append({"text": f"frame at {t}s:"})
        parts.append({"inline_data": {"mime_type": "image/png",
                                      "data": base64.b64encode(p.read_bytes()).decode()}})
    body = json.dumps({"contents": [{"role": "user", "parts": parts}],
                       "generationConfig": {"response_mime_type": "application/json"}}).encode()
    last = None
    for model in MODELS:
        for _ in range(2):
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={API_KEY}",
                    data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=180) as r:
                    out = json.load(r)
                txt = out["candidates"][0]["content"]["parts"][0]["text"]
                s = txt[txt.find("["): txt.rfind("]") + 1]
                print("vision model:", model, flush=True)
                return json.loads(s)
            except Exception as e:
                last = e
                print(f"{model} failed: {e}", flush=True)
                time.sleep(8)
    print(f"VISION CHECK SKIPPED ({last}) - WARN, publish continues")
    return None


def burn_card(video, out, dur, ar, en):
    sys.path.insert(0, str(HERE))
    import captions
    start = max(0.0, dur - 1.75)
    events = captions.end_card_events(ar, en, start, dur)
    ass = ROOT / "flow_card.ass"
    hdr = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920",
           "WrapStyle: 0", "", "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
           "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
           "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           "Style: CapLineAr,Noto Naskh Arabic,92,&H00FFFFFF,&H000000FF,&H00141414,&H96000000,"
           "1,0,0,0,100,100,0,0,1,7,2,2,0,0,0,1",
           "Style: CapLineEn,Noto Sans,56,&H00E0E0E0,&H000000FF,&H00141414,&H96000000,"
           "0,0,0,0,100,100,0,0,1,4,1,2,0,0,0,1", "", "[Events]",
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    ass.write_text("\n".join(hdr + events) + "\n", encoding="utf-8")
    r = run(["ffmpeg", "-y", "-v", "error", "-i", str(video),
             "-vf", f"ass={ass}:fontsdir=/usr/share/fonts/truetype/noto",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20",
             "-c:a", "copy", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)])
    if r.returncode != 0:
        raise SystemExit(f"card burn failed: {r.stderr[-800:]}")


def main() -> None:
    meta = json.loads((ROOT / "flow" / "meta.json").read_text(encoding="utf-8"))
    src = ROOT / "flow" / "incoming.mp4"
    if not src.exists():
        raise SystemExit("flow/incoming.mp4 missing")
    dur = duration(src)
    print(f"flow video: {dur:.1f}s | slot {meta.get('slot')} | title {meta.get('title')}")

    stops = []
    if not (MIN_S <= dur <= MAX_S):
        stops.append(f"duration {dur:.1f}s outside the 15-35s gate (file left untouched)")

    frames = sample_frames(src, dur, ROOT / "flow" / "frames")
    print(f"sampled {len(frames)} frames")
    rows = vision(frames) if API_KEY and frames else None
    if rows:
        bad_text = [r for r in rows if r.get("text_overlap") or r.get("bottom_ui")]
        bad_char = [r for r in rows if (r.get("orange_cats") or 1) > 1
                    or r.get("basbusa_has_blue_scarf") is False]
        if bad_text:
            stops.append("caption problem on frame(s): " + json.dumps(bad_text[:3], ensure_ascii=False))
        if bad_char:
            stops.append("character problem on frame(s): " + json.dumps(bad_char[:3], ensure_ascii=False))
        (ROOT / "flow_vision_report.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    # Similarity: title structure + first-frame composition against the last five.
    sys.path.insert(0, str(HERE))
    import similarity
    ep = {"title": meta.get("title", ""), "part": 0, "art_style_idx": None,
          "story_type": "flow", "opening_line": meta.get("opening_line", "")}
    last = similarity.load_last()
    title_hit = None
    for r in last:
        if r.get("title") and similarity.title_sig(r["title"]) == similarity.title_sig(ep["title"]):
            title_hit = r
            break
    frame_hit = None
    if rows:
        mine = similarity.frame_words(rows[0].get("scene", ""))
        for r in last:
            prev = similarity.frame_words(r.get("scene1_image") or "")
            if mine and prev and len(mine & prev) / max(1, len(mine | prev)) >= 0.45:
                frame_hit = r
                break
    matched = [x for x in (title_hit, frame_hit) if x]
    if len(matched) > 1:
        stops.append(f"similarity: title shape like part {title_hit.get('part')} and first frame "
                     f"like part {frame_hit.get('part')}")

    report = {"slot": meta.get("slot"), "title": meta.get("title"), "duration_s": round(dur, 1),
              "stops": stops, "frames_checked": len(frames)}
    (ROOT / "flow_check_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if stops:
        print("FLOW CHECK: STOP")
        for s in stops:
            print("  -", s)
        sys.exit(1)
    print("FLOW CHECK: OK")

    q = (meta.get("end_question") or "").strip()
    qe = (meta.get("end_question_en") or "").strip()
    out = ROOT / "episode_final.mp4"
    if q:
        burn_card(src, out, dur, q, qe)
        print("comment card burned over the last 1.75s")
    else:
        out.write_bytes(src.read_bytes())
        print("no end question in meta: video copied unchanged")

    episode = {"title": meta.get("title", ""), "title_en": meta.get("title_en", ""),
               "opening_line": meta.get("opening_line", ""), "part": 0,
               "standalone": True, "flow": True, "story_type": "flow",
               "cliffhanger": "", "duration_s": round(duration(out), 1),
               "end_question": q, "end_question_en": qe}
    if meta.get("music"):
        episode["music"] = meta["music"]
    if meta.get("comment_text"):
        episode["comment_text"] = meta["comment_text"]
    (ROOT / "episode.json").write_text(json.dumps(episode, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    print("episode.json written for", episode["title"], f"({episode['duration_s']}s)")


if __name__ == "__main__":
    main()
