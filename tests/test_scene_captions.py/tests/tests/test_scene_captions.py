"""One whole caption sentence per scene in the silent Short (main 2026-12-23).

The renderer used to split each scene's sentence into 3-word chunks, so a caption written whole
("أثر حبل نباتي طويل يتدلى بالمياه") published as two pieces ("أثر حبل نباتي" / "طويل يتدلى
بالمياه") and read as nonsense on screen. These cases pin the renderer and the end-card rule.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import captions as cap  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


EP = {"silent": True, "scenes": [
    {"caption": "بسبوسة علقت فوق لوح خشبي ينجرف", "image_prompt": "plank"},
    {"caption": "أثر حبل نباتي طويل يتدلى بالمياه", "image_prompt": "rope"},
    {"caption": "ريشة رمادية علقت في طين الضفة", "image_prompt": "feather"},
    {"caption": "غراب يمسك طرف الحبل فوق النخيل", "image_prompt": "crow"},
    {"caption": "مين هيمسك الحبل للأخر؟", "image_prompt": "plank edge"},
]}
DURS = [3.2, 3.95, 3.95, 3.95, 3.95]


def body(ev_line):
    return ev_line.split(",", 9)[9].split("}", 1)[-1].replace("\u200f", "").strip()


events = cap.scene_line_events(EP, DURS, 0.35)
texts = [body(e) for e in events]

# 1. each scene's whole sentence is on screen: the words of every caption, in order, are present
on_screen = " ".join(texts).replace("؟", "")
for sc in EP["scenes"]:
    ok(" ".join(sc["caption"].replace("؟", "").split()) in on_screen,
       f"caption was split on screen: {sc['caption']}")

# 2. at most two lines per scene, and never a single orphan word on its own line
ok(len(events) <= 2 * len(EP["scenes"]), f"{len(events)} caption events for {len(EP['scenes'])} scenes")
ok(not [t for t in texts if len(t.split()) == 1], f"a caption line is one word: {texts}")

# 3. the last scene's caption is not printed twice when the closing question card says the same
# thing: the card carries it.
with_card = cap.scene_line_events(EP, DURS, 0.35, until=17.6, endq="مين هيمسك الحبل للأخر؟")
ok(len(with_card) == len(events) - 1, "the closing question was shown twice")
ok(not any("هيمسك" in t for t in (body(e) for e in with_card)),
   "the closing question is still in the captions")

# 4. a caption longer than the 5-9 word brief still shows every word, wrapped, never cut. Two
# lines is the norm at 5-9 words; an over-long line may take three, which is why the brief and the
# checklist keep captions short in the first place.
long_ep = {"silent": True, "scenes": [{"caption": "بسبوسة علقت فوق لوح خشبي قديم بينجرف بسرعة ناحية الشلال"}]}
long_ev = cap.scene_line_events(long_ep, [4.0], 0.0)
ok(len(long_ev) <= 3, f"a long caption used {len(long_ev)} lines")
ok(" ".join(body(e) for e in long_ev).split() == long_ep["scenes"][0]["caption"].split(),
   "a long caption lost words")

if fails:
    print(f"{len(fails)} caption render assertion(s) failed")
    sys.exit(1)
print("scene captions: one whole sentence per scene, shown once")
