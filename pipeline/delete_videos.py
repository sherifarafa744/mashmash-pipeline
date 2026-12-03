"""Delete listed videos (explicit ids only, one safety pass each).

  VIDEO_IDS="id1,id2" python3 pipeline/delete_videos.py

Deletes via videos.delete. Each id is re-fetched first and its title/status is
printed before deletion, so the run log shows exactly what was removed.
"""
import json, os, pathlib, sys, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from upload import access_token


def main() -> None:
    ids = [v.strip() for v in os.environ.get("VIDEO_IDS", "").split(",") if v.strip()]
    if not ids:
        raise SystemExit("VIDEO_IDS env is required (comma-separated)")
    tok = access_token()
    for vid in ids:
        req = urllib.request.Request(
            f"https://www.googleapis.com/youtube/v3/videos?part=status,snippet&id={vid}",
            headers={"Authorization": f"Bearer {tok}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            items = json.load(r).get("items", [])
        if not items:
            print(f"{vid}: NOT FOUND (already gone?), skipped")
            continue
        st, snip = items[0]["status"], items[0]["snippet"]
        print(f"{vid}: deleting ({st.get('privacyStatus')}) '{snip.get('title', '')[:70]}'")
        if st.get("privacyStatus") == "public":
            # never delete a live episode by accident
            print(f"{vid}: is PUBLIC - refusing to delete, skipped")
            continue
        req = urllib.request.Request(f"https://www.googleapis.com/youtube/v3/videos?id={vid}",
                                     method="DELETE",
                                     headers={"Authorization": f"Bearer {tok}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"{vid}: deleted (HTTP {r.status})")


if __name__ == "__main__":
    main()
