"""The long slot's script must carry enough words for 35-40s of voice (main 2026-12-22).

The 18Z build wrote 50 spoken words, the voice came back at 24.1s, and gen_voice stopped the build
14 minutes in with no time left. The word count is known at script time, so it is checked there.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import standalone as sd  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


def ep_with(words_per_scene):
    return {"scenes": [{"narration": " ".join(["كلمة"] * n)} for n in words_per_scene]}


# 1. the live failure: 50 words is short for the long slot
live = ep_with([10, 10, 10, 10, 10])
res = sd.long_length_problems(live, long_slot=True)
ok(len(res) == 1 and "50 spoken words" in res[0], f"the live 50-word script was not flagged: {res}")
ok(sd.is_soft(res[0]), "the length problem is not soft, so it would kill the build")

# 2. a script inside the band passes
ok(sd.long_length_problems(ep_with([15, 15, 15, 15, 15]), long_slot=True) == [],
   "a 75-word script was flagged")

# 3. too many words is flagged the other way
res = sd.long_length_problems(ep_with([20, 20, 20, 20, 20]), long_slot=True)
ok(len(res) == 1 and "run long" in res[0], f"a 100-word script was not flagged: {res}")

# 4. the short slot is untouched by this rule
ok(sd.long_length_problems(ep_with([4, 4, 4, 4, 4]), long_slot=False) == [],
   "the short slot was measured against the long band")

if fails:
    print(f"{len(fails)} long-length assertion(s) failed")
    sys.exit(1)
print("long length: the long slot's word count is checked at script time")
