"""List the channel's uploads with view counts (read-only, for audits).

  python3 pipeline/channel_videos.py
Prints one line per video: id | publishedAt | privacy | views | title
"""
import json, os, pathlib, sys, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from upload import access_token


def get(url, tok):
    with urllib.request.urlopen(urllib.request.Request(
            url, headers={"Authorization": f"Bearer {tok}"}), timeout=60) as r:
        return json.load(r)


def main() -> None:
    tok = access_token()
    ch = get("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true", tok)
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], ""
    while True:
        pl = get(f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&playlistId={uploads}&maxResults=50{page}", tok)
        ids += [(it["snippet"]["resourceId"]["videoId"], it["snippet"]["publishedAt"], it["snippet"]["title"])
                for it in pl.get("items", [])]
        page = "&pageToken=" + pl["nextPageToken"] if pl.get("nextPageToken") else ""
        if not page:
            break
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        st = get("https://www.googleapis.com/youtube/v3/videos?part=status,statistics&id=" + ",".join(v[0] for v in chunk), tok)
        stats = {v["id"]: v for v in st.get("items", [])}
        for vid, pub, title in chunk:
            s = stats.get(vid, {})
            views = s.get("statistics", {}).get("viewCount", "?")
            priv = s.get("status", {}).get("privacyStatus", "?")
            print(f"{vid} | {pub} | {priv} | {views} views | {title[:80]}")


if __name__ == "__main__":
    main()
