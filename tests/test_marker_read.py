"""A read that cannot answer must not pass as an absence (main 2027-01-01).

Every claim-tag read on 2027-01-01 came back "not found" through a reader that could not read the
ref at all, and that false absence was trusted as "the slot is free". marker_exists now answers
True, False or None, and only a real 404 is an absence.
"""
import io, os, sys, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
os.environ.setdefault("GH_TOKEN", "test-token")
os.environ.setdefault("GITHUB_REPOSITORY", "example/repo")
import slot  # noqa: E402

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


def patch(fn):
    slot.urllib.request.urlopen = fn


REF = "refs/tags/slot-claim-2027-01-02-0900Z"

patch(lambda req, timeout=30: Resp(b'{"ref": "%s"}' % REF.encode()))
ok(slot.marker_exists(REF) is True, "a present ref did not read as present")


def not_found(req, timeout=30):
    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", None, None)


patch(not_found)
ok(slot.marker_exists(REF) is False, "a 404 did not read as absent")


def boom(req, timeout=30):
    raise urllib.error.URLError("connection reset")


patch(boom)
ok(slot.marker_exists(REF) is None, "a transport error was reported as an absence")

if fails:
    print(f"{len(fails)} marker-read assertion(s) failed")
    raise SystemExit(1)
print("marker read: present, absent and unreadable are three different answers")
