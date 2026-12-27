"""The two halves of a fallback title must say the same thing (main 2026-12-27).

The 27 Dec 20:00 long published as "بسبوسة والاتهام في القاهرة | Basbusa and the Clock in Cairo":
the Arabic half came from the first word of the premise's danger_kind (an accusation) and the
English half from the last word of the premise id ("clock"). Two different things, one title.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import upload  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


CLOCK = {"id": "cairo-market-clock",
         "danger_kind": "اتهام ظلم لازم يتصلح قبل ما السوق يفتح",
         "problem": "ساعة الفكهاني وقعت واتكسرت قبل ما السوق يفتح، وكل السوق شاكك إن بسبوسة اللي كسرتها"}
SEAGULL = {"id": "port-said-ferry-seagull",
           "danger_kind": "نورس طماع ومزعج يصر على خطف الطعام",
           "problem": "نورس طماع بيخطف الطعام من إيد العمال"}

# 1. the pair the 20:00 long actually got is refused: its Arabic half is not the stated trouble
ar, en = upload.title_thing(dict(CLOCK))
ok((ar, en) == ("", ""), f"the mismatched pair was used again: {(ar, en)}")

# 2. a premise that names its own pair is believed
ar, en = upload.title_thing({**CLOCK, "title_thing_ar": "الساعة", "title_thing_en": "Clock"})
ok((ar, en) == ("الساعة", "Clock"), f"an explicit pair was ignored: {(ar, en)}")

# 3. a premise whose two halves do come from one trouble keeps its thing
ar, en = upload.title_thing(dict(SEAGULL))
ok((ar, en) == ("النورس", "Seagull"), f"a matched pair was dropped: {(ar, en)}")

# 4. with the thing dropped the fallback title is still a complete, matched pair
t, e = upload.fallback_title_pair("سوق العتبة في القاهرة", 1, "", "")
ok("بسبوسة" in t and "الجزء 1" in t, f"the place-only Arabic title is wrong: {t}")
ok("Basbusa" in e and "Part 1" in e, f"the place-only English title is wrong: {e}")

# 5. the premise that caused tonight's title carries the explicit pair now
prem = json.load(open(os.path.join(os.path.dirname(__file__), "..", "premises.json")))
items = prem if isinstance(prem, list) else prem.get("premises", [])
clock = [p for p in items if isinstance(p, dict) and p.get("id") == "cairo-market-clock"]
ok(clock and clock[0].get("title_thing_ar") == "الساعة" and clock[0].get("title_thing_en") == "Clock",
   f"the cairo-market-clock premise does not carry its pair: {clock}")

if fails:
    print(f"{len(fails)} title-pair assertion(s) failed")
    raise SystemExit(1)
print("title pair: both halves come from one trouble, or the title names the place alone")
