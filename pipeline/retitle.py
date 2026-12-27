"""Metadata-only repair for one video: the title, a piece of the description, or both.

Reads the live snippet, changes only what it was given, writes it back. main 2026-12-27: the
title of the 18Z long was fixed but its description still carried the old English story line
("In this story: Basbusa and the Clock in Cairo | Part 1"), because this script only ever
touched the title.

Env: VID (required), NEW_TITLE (optional), DESC_OLD + DESC_NEW (optional pair)."""
import os, sys, json, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from upload import access_token

vid = os.environ["VID"]
new = (os.environ.get("NEW_TITLE") or "").strip()
old_text = os.environ.get("DESC_OLD") or ""
new_text = os.environ.get("DESC_NEW") or ""
if not new and not old_text:
    raise SystemExit("nothing to change: set NEW_TITLE or DESC_OLD/DESC_NEW")
tok = access_token()
H = {"Authorization": f"Bearer {tok}"}
r = json.load(urllib.request.urlopen(urllib.request.Request(
    f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={vid}", headers=H), timeout=60))
sn = r["items"][0]["snippet"]
print("old title:", sn["title"])
if new:
    sn["title"] = new
    print("new title:", new)
if old_text:
    desc = sn.get("description") or ""
    if old_text not in desc:
        # refuse rather than guess: a replacement that found nothing means the description is
        # not what this run was written for.
        print("description does not contain the text to replace; nothing changed")
        print("live description:", desc)
        raise SystemExit(2)
    sn["description"] = desc.replace(old_text, new_text)
    print(f"description: replaced {old_text!r} with {new_text!r}")
for k in ("thumbnails", "channelTitle", "localized", "publishedAt", "channelId", "liveBroadcastContent"):
    sn.pop(k, None)
req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=snippet",
    data=json.dumps({"id": vid, "snippet": sn}).encode(), method="PUT",
    headers={**H, "Content-Type": "application/json"})
out = json.load(urllib.request.urlopen(req, timeout=60))
print("new title:", out["snippet"]["title"])
print("new description:\n" + (out["snippet"].get("description") or ""))
