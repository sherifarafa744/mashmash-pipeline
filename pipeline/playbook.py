"""The playbook: prompt recipes and format rules, read by every build.

playbook/recipes.json is the machine copy; playbook/PLAYBOOK.md is the same thing
in prose with the scores. A build that cannot read the recipes stops here: no
episode writes a prompt without them.

  python pipeline/playbook.py block     -> print the block a build appends to its system prompt
  python pipeline/playbook.py record    -> append this build to playbook/scores.jsonl
  python pipeline/playbook.py views     -> append public view counts (needs the YouTube secrets)
"""
import json, os, pathlib, subprocess, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
RECIPES = ROOT / "playbook" / "recipes.json"
SCORES = ROOT / "playbook" / "scores.jsonl"


def load() -> dict:
    try:
        return json.loads(RECIPES.read_text(encoding="utf-8"))
    except Exception as e:
        raise SystemExit(f"PLAYBOOK MISSING: {RECIPES} unreadable ({e}) - a build never writes a prompt without it")


def prompt_block() -> str:
    d = load()
    b, cast = d["beats"], d["cast_lock"]
    fmt = (d.get("format") or {}).get("silent_standalone") or {}

    def bullets(xs):
        return "\n".join("  - " + x for x in xs)

    out = ["PROMPT PLAYBOOK (playbook/PLAYBOOK.md, written from our own results - follow it exactly):",
           "",
           "FIRST FRAME - the surprise is already happening, large and central, Basbusa in the same shot:",
           bullets(b["first_frame"]["must"]),
           "  Never: " + "; ".join(b["first_frame"]["must_not"]) + ".",
           "  " + b["first_frame"]["say_it_as_a_picture"],
           "",
           "STORY - " + b["story"]["goal"] + " Must: " + "; ".join(b["story"]["must"]) + ". Never: " + "; ".join(b["story"]["must_not"]) + ".",
           "MOTION BEAT - " + b["motion"]["goal"] + " Must: " + "; ".join(b["motion"]["must"]) + ".",
           "REACTION BEAT - " + b["reaction"]["goal"] + " Must: " + "; ".join(b["reaction"]["must"]) + ".",
           "ENDING - " + b["ending"]["goal"] + " Must: " + "; ".join(b["ending"]["must"])
           + ". Never: " + "; ".join(b["ending"]["must_not"]) + ".",
           "",
           "CAST AND STYLE LOCK:",
           bullets(cast["must"]),
           "  Never: " + "; ".join(cast["must_not"]) + "."]
    if fmt:
        out.append(f"FORMAT: {fmt['duration_s'][0]}-{fmt['duration_s'][1]}s, "
                   f"{fmt['scenes'][0]}-{fmt['scenes'][1]} scenes, no voiceover, Arabic caption at most "
                   f"{fmt['caption_ar_max_words']} words, the Egyptian place named in the title.")
    for beat in b.values():
        for lesson in beat.get("lessons") or []:
            out.append("LESSON: " + lesson)
    return "\n".join(out)


def _duration(path: pathlib.Path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=60)
        return round(float(r.stdout.strip()), 2)
    except Exception:
        return None


def _append(row: dict) -> None:
    SCORES.parent.mkdir(exist_ok=True)
    with SCORES.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def record() -> None:
    ep = json.loads((ROOT / "episode.json").read_text(encoding="utf-8"))
    row = {
        "kind": "episode",
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "title": ep.get("title"), "title_en": ep.get("title_en"),
        "standalone": bool(ep.get("standalone")), "part": ep.get("part"),
        "story_type": ep.get("story_type"), "premise_id": ep.get("premise_id"),
        "surprise_en": ep.get("surprise_en"),
        "scenes": len(ep.get("scenes") or []),
        "duration_s": _duration(ROOT / "episode_final.mp4"),
        "end_question": ep.get("end_question"),
        "publish_at": os.environ.get("PUBLISH_AT"),
        "run_id": os.environ.get("GITHUB_RUN_ID"),
    }
    _append(row)
    print("playbook record:", row["title"], row["duration_s"], "s")


def views() -> None:
    """Append a snapshot of public view counts; skips a video whose count has not moved."""
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import channel_videos as cv
    tok = cv.access_token()
    ch = cv.get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true", tok)
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    pl = cv.get("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&playlistId="
                f"{uploads}&maxResults=20", tok)
    ids = [(it["snippet"]["resourceId"]["videoId"], it["snippet"]["title"]) for it in pl.get("items", [])]
    if not ids:
        print("playbook views: nothing on the channel")
        return
    st = cv.get("https://www.googleapis.com/youtube/v3/videos?part=statistics&id="
                + ",".join(v for v, _ in ids), tok)
    counts = {v["id"]: int(v["statistics"].get("viewCount", 0)) for v in st.get("items", [])}
    last = {}
    if SCORES.exists():
        for line in SCORES.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("kind") == "views":
                last[r["video_id"]] = r.get("views")
    added = 0
    for vid, title in ids:
        n = counts.get(vid)
        if n is None or last.get(vid) == n:
            continue
        _append({"kind": "views", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "video_id": vid, "title": title, "views": n})
        added += 1
    print(f"playbook views: {added} snapshot(s) added")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "block"
    if cmd == "block":
        print(prompt_block())
    elif cmd == "record":
        record()
    elif cmd == "views":
        views()
    else:
        raise SystemExit("usage: playbook.py block|record|views")


if __name__ == "__main__":
    main()
