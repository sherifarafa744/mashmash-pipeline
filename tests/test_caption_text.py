"""A caption must be a complete, readable line (main 2026-12-22).

Two burned captions published broken: "مقطوع تسقط الهواية" and "محفورة بإيد النمور". This covers
the mechanical faults a string can prove. Meaning is not decidable here.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import standalone as sd  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


def caps(*texts):
    return {"scenes": [{"caption": t} for t in texts]}


# 1. a real caption is not touched
ok(sd.caption_problems(caps("بسبوسة شافت الريشة في الدرج")) == [], "a good caption was flagged")

# 2. a fragment is flagged
ok(any("fragment" in p for p in sd.caption_problems(caps("الريشة"))), "a one-word caption passed")

# 3. a caption that stops on a particle is flagged
ok(any("particle" in p for p in sd.caption_problems(caps("الريشة وقعت من فوق"))),
   "a caption stopping on a particle passed")

# 4. a repeated word is flagged
ok(any("repeats" in p for p in sd.caption_problems(caps("الريشة ريشة سودا في الدرج"))),
   "a repeated word passed")

# 5. the two live broken lines are three words each, so the 2026-12-23 rule catches them
# mechanically: a silent caption is a whole sentence, not a piece of one.
live = caps("مقطوع تسقط الهواية", "محفورة بإيد النمور")
lp = sd.caption_problems(live)
ok(len(lp) == 2 and all("too short" in p for p in lp),
   f"the short-caption rule did not catch both live lines: {lp}")

# 5a. a line long enough to pass the mechanical rules can still be nonsense. That class is the
# model review's job, and the test records the gap instead of hiding it.
nonsense = caps("الريشة شافت الباب في الدرج")
ok(sd.caption_problems(nonsense) == [],
   f"a mechanical rule now catches long nonsense - update this test: {sd.caption_problems(nonsense)}")

# 5b. the model review turns its verdict into soft problems, and never raises on a bad answer
sd._premise_call = lambda user: '{"bad": [1, 2]}'
res = sd.caption_review(live)
ok(len(res) == 2 and all("soft" in r for r in res), f"the review did not flag both: {res}")
sd._premise_call = lambda user: "not json"
ok(sd.caption_review(live) == [], "a bad review answer was not swallowed")
sd._premise_call = lambda user: (_ for _ in ()).throw(RuntimeError("outage"))
ok(sd.caption_review(live) == [], "an outage in the review did not fall through")

# 6. the problems are soft, so they re-ask instead of killing the slot
ok(sd.is_soft("scene 1 caption is a fragment, not a sentence: 'الريشة' (soft)"),
   "the caption problem is not on the soft list")

if fails:
    print(f"{len(fails)} caption assertion(s) failed")
    sys.exit(1)
print("caption text: a complete line or it is flagged before publish")
