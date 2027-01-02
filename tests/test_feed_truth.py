"""A feed that cannot vouch is not evidence that nothing published (main 2027-01-02).

This channel's feed stopped updating: its newest entry was weeks old while videos kept going out.
Two checks leaned on it as if its silence meant "not published" - the rescue's publication check
and the hand tools' ids check. The rescue now only takes a "yes" from the feed, and the ids check
asks YouTube about each video directly.
"""
import datetime as dt, io, json, os, sys, urllib.error
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import published_guard as guard  # noqa: E402
import rescue_slot as rescue  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


class Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


SLOT = "2027-01-02T18:00:00.000Z"

# --- the rescue's feed check: only a "yes" counts, staleness is a doubt
def feed_xml(hours_old):
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_old)).strftime(
        "%Y-%m-%dT%H:%M:%S+00:00")
    return f"<feed><entry><published>{when}</published></entry></feed>".encode()


with patch.object(rescue.urllib.request, "urlopen", lambda *a, **k: Resp(feed_xml(30 * 24))):
    ok(rescue.feed_published_near(SLOT) is None, "a 30-day-stale feed answered instead of doubting")
with patch.object(rescue.urllib.request, "urlopen", lambda *a, **k: Resp(feed_xml(2))):
    ok(rescue.feed_published_near(SLOT) is False, "a fresh feed did not answer 'not near this slot'")
near = f"<feed><entry><published>{SLOT.replace('.000Z', '+00:00')}</published></entry></feed>".encode()
with patch.object(rescue.urllib.request, "urlopen", lambda *a, **k: Resp(near)):
    ok(rescue.feed_published_near(SLOT) is True, "an entry at the slot did not read as published")
with patch.object(rescue.urllib.request, "urlopen",
                  lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("down"))):
    ok(rescue.feed_published_near(SLOT) is None, "an unreadable feed answered instead of doubting")

# --- the hand tool's ids check: ask YouTube about the video itself
with patch.object(guard.urllib.request, "urlopen",
                  lambda *a, **k: Resp(json.dumps({"title": "x"}).encode())):
    ok(guard.oembed_live("abc123") is True, "a public video did not read as public")
with patch.object(guard.urllib.request, "urlopen",
                  lambda *a, **k: (_ for _ in ()).throw(http_error(401))):
    ok(guard.oembed_live("abc123") is False, "a private video did not read as not public")
with patch.object(guard.urllib.request, "urlopen",
                  lambda *a, **k: (_ for _ in ()).throw(http_error(404))):
    ok(guard.oembed_live("abc123") is False, "a missing video did not read as not public")
with patch.object(guard.urllib.request, "urlopen",
                  lambda *a, **k: (_ for _ in ()).throw(http_error(500))):
    ok(guard.oembed_live("abc123") is None, "an oEmbed 500 answered instead of doubting")
with patch.object(guard.urllib.request, "urlopen",
                  lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("down"))):
    ok(guard.oembed_live("abc123") is None, "an unreadable oEmbed answered instead of doubting")

if fails:
    print(f"{len(fails)} feed-truth assertion(s) failed")
    raise SystemExit(1)
print("feed truth: a stale or unreadable feed doubts, and a hand tool asks about the video itself")
