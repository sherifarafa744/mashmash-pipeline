"""Metadata-only title fix for one video: reads the live snippet, changes only the title, writes it back."""
import os, sys, json, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from upload import access_token
vid, new = os.environ["VID"], os.environ["NEW_TITLE"]
tok = access_token()
H = {"Authorization": f"Bearer {tok}"}
r = json.load(urllib.request.urlopen(urllib.request.Request(
    f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={vid}", headers=H), timeout=60))
sn = r["items"][0]["snippet"]
print("old title:", sn["title"])
sn["title"] = new
for k in ("thumbnails", "channelTitle", "localized", "publishedAt", "channelId", "liveBroadcastContent"):
    sn.pop(k, None)
req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=snippet",
    data=json.dumps({"id": vid, "snippet": sn}).encode(), method="PUT",
    headers={**H, "Content-Type": "application/json"})
out = json.load(urllib.request.urlopen(req, timeout=60))
print("new title:", out["snippet"]["title"])
