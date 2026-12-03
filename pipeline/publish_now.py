"""Set listed videos PUBLIC right now (user rule 2026-12-03: no private stage).

  VIDEO_IDS="id1,id2" python3 pipeline/publish_now.py

Fetches each video's current status first and prints before/after, so the run
log shows exactly which videos were flipped.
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
            print(f"{vid}: NOT FOUND, skipped")
            continue
        snip, st = items[0]["snippet"], items[0]["status"]
        print(f"{vid}: was {st.get('privacyStatus')} ({snip.get('title', '')[:70]})")
        body = json.dumps({"id": vid, "snippet": {"title": snip["title"], "description": snip.get("description", ""),
                                                  "categoryId": snip.get("categoryId", "24")},
                           "status": {"privacyStatus": "public",
                                      "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False)}}).encode()
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=status,snippet",
                                     data=body, method="PUT",
                                     headers={"Authorization": f"Bearer {tok}",
                                              "Content-Type": "application/json; charset=UTF-8"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.load(r)
        print(f"{vid}: now {out['status'].get('privacyStatus')}")


if __name__ == "__main__":
    main()
