"""Refuse a manual tool that would publish into a slot that already published (main 2026-12-29).

rebuild-gated and publish-now are hand tools. Both could publish a second video for a slot that
already went out - the same class of mistake as a rescue firing on a slot that did publish. This
runs as the first step of each and stops the run when the evidence says the thing is already live:

  slot mode (PUBLISH_AT set): refuse when the episode log has a row for that slot, or the channel
  feed carries an entry published within 30 minutes of it.

  ids mode (VIDEO_IDS set): refuse when any of those ids is already in the channel feed, which
  means it is already public.

An unreadable feed is a refusal, not a pass: a hand tool is where a human is standing by, and a
doubt there is worth stopping for.

  PUBLISH_AT=2026-11-27T18:00:00.000Z python pipeline/published_guard.py
  VIDEO_IDS=abc123,def456 python pipeline/published_guard.py
"""
import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import slot  # noqa: E402

FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=UCby61oMRMmqNycg5-PVAlIA"
FEED_WINDOW_S = 30 * 60


def feed_entries():
    """[(video_id, published_datetime)] from the channel feed, or None when it cannot be read."""
    try:
        req = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            xml = r.read().decode("utf-8", "replace")
    except Exception as e:
        print("guard: channel feed unreadable:", e, flush=True)
        return None
    if "<entry>" not in xml:
        print("guard: channel feed has no entries:", xml[:120], flush=True)
        return None
    out = []
    for entry in re.findall(r"<entry>.*?</entry>", xml, re.S):
        vid = re.search(r"<yt:videoId>(.*?)</yt:videoId>", entry)
        pub = re.search(r"<published>(.*?)</published>", entry)
        if not vid or not pub:
            continue
        try:
            when = dt.datetime.fromisoformat(pub.group(1).strip().replace("Z", "+00:00"))
        except Exception:
            print("guard: channel feed carries an unreadable timestamp:", pub.group(1), flush=True)
            return None
        out.append((vid.group(1).strip(), when))
    return out


def oembed_live(video_id: str):
    """True when YouTube's oEmbed answers for this id (it is public), False when it answers that
    it is not (401/403/404), None when the answer could not be read.

    main 2027-01-02: the ids check leaned on the channel feed, and this channel's feed is stale -
    a short, old list that says "not in the feed" about videos that are already live. A hand tool
    could publish a second time over a video that was already public. oEmbed answers per video
    and it answers now."""
    url = ("https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v="
           + video_id)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
        return bool(data.get("title") or data.get("html"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            return False
        print(f"guard: oEmbed unreadable for {video_id}: HTTP {e.code}", flush=True)
        return None
    except Exception as e:
        print(f"guard: oEmbed unreadable for {video_id}: {e}", flush=True)
        return None


def logged_slots():
    try:
        text = (ROOT / "episode_log.jsonl").read_text(encoding="utf-8")
    except OSError as e:
        print("guard: episode log unreadable:", e, flush=True)
        return None
    slots = set()
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get("publish_at"):
            slots.add(str(row["publish_at"]))
    return slots


def main() -> None:
    publish_at = (os.environ.get("PUBLISH_AT") or "").strip()
    ids = [v.strip() for v in (os.environ.get("VIDEO_IDS") or "").split(",") if v.strip()]
    if not publish_at and not ids:
        raise SystemExit("guard: neither PUBLISH_AT nor VIDEO_IDS is set")

    entries = feed_entries()
    if entries is None:
        raise SystemExit("guard: REFUSING - the channel feed could not be read, so a publication "
                         "cannot be ruled out")

    if publish_at:
        logged = logged_slots()
        if logged is None:
            raise SystemExit("guard: REFUSING - the episode log could not be read")
        if publish_at in logged:
            raise SystemExit(f"guard: REFUSING - the episode log already has a row for {publish_at}")
        want = slot.parse(publish_at).timestamp()
        near = [(v, w) for v, w in entries if abs(w.timestamp() - want) <= FEED_WINDOW_S]
        if near:
            v, w = near[0]
            raise SystemExit(f"guard: REFUSING - the channel feed has {v} published at "
                             f"{w.isoformat()} for the slot {publish_at}")
        print(f"guard: {publish_at} is free - no log row, nothing in the feed within 30 minutes")

    if ids:
        live = [v for v, _ in entries]
        already = [i for i in ids if i in live]
        if already:
            raise SystemExit("guard: REFUSING - already public in the channel feed: "
                             + ", ".join(already))
        for vid in ids:
            state = oembed_live(vid)
            if state is None:
                raise SystemExit(f"guard: REFUSING - could not read whether {vid} is already "
                                 f"public")
            if state:
                raise SystemExit(f"guard: REFUSING - {vid} is already public on YouTube")
        print("guard: none of the requested ids is public yet (oEmbed, and not in the feed): "
              + ", ".join(ids))


if __name__ == "__main__":
    main()
