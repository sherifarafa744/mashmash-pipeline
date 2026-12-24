"""One world per day, across both slots (main 2026-12-21).

The 17:00 Short and the 20:00 long both used Rashid and the mirrors, and the long was titled
"Part 1" - so a viewer who had seen the Short had already seen the end of the story before its
beginning. The rule: before a build, the slot must not take a world another slot used the same
day. A repeat is a re-ask at script time, and a flag if it survives the three attempts.
"""
import json, os, pathlib, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import standalone as sd  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


SHORT = {"publish_at": "2026-12-21T15:00:00.000Z", "title": "مين هينقذ بسبوسة في رشيد؟ 🪞",
         "opening_line": "المرايا في رشيد بتلمع والباب بيقفل لوحده.", "premise_id": "rashid-mirror-room",
         "setting": "بيت قديم في رشيد مليان مرايا"}
YESTERDAY = {"publish_at": "2026-12-20T18:00:00.000Z", "title": "سر الفانوس في خان الخليلي",
             "opening_line": "فانوس كبير اتكسر في الخان.", "premise_id": "khan-lantern",
             "setting": "خان الخليلي وقت المغرب"}

tmp = pathlib.Path(tempfile.mkdtemp())
(tmp / "episode_log.jsonl").write_text(
    json.dumps(YESTERDAY, ensure_ascii=False) + "\n" + json.dumps(SHORT, ensure_ascii=False) + "\n",
    encoding="utf-8")
old_root = sd.ROOT
sd.ROOT = tmp

# 1. only today's rows are in scope
rows = sd.today_rows("2026-12-21")
ok([r.get("premise_id") for r in rows] == ["rashid-mirror-room"], f"today_rows picked {rows}")

# 2. the same premise on the same day is a problem
ep_same = {"premise_id": "rashid-mirror-room", "title": "بسبوسة والمراية التانية | الجزء 1",
           "opening_line": "مراية في رشيد بتوريك حاجة تانية.", "setting": "بيت قديم في رشيد مليان مرايا"}
prob = sd.same_day_world(ep_same, "2026-12-21")
ok(len(prob) == 1 and "rashid-mirror-room" in prob[0], f"the repeated premise was not caught: {prob}")

# 3. a different premise id but the same world is caught by the words
ep_words = {"premise_id": "some-other-id", "title": "مين في المرايا؟ | الجزء 1",
            "opening_line": "المرايا في رشيد مش بتعكس صح.", "setting": "بيت في رشيد"}
prob = sd.same_day_world(ep_words, "2026-12-21")
ok(any("shares" in p for p in prob), f"a repeated world under a new premise id was not caught: {prob}")

# 4. a genuinely different world passes
ep_new = {"premise_id": "alex-corniche-wheel", "title": "العجلة وقفت في إسكندرية",
          "opening_line": "العجلة الكبيرة وقفت والبحر بيعلى.", "setting": "كورنيش الإسكندرية بالليل"}
ok(sd.same_day_world(ep_new, "2026-12-21") == [], f"a fresh world was flagged: {sd.same_day_world(ep_new, '2026-12-21')}")

# 5. yesterday's episode does not count against today
ok(sd.same_day_world({"premise_id": "khan-lantern", "title": "خان الخليلي", "opening_line": "فانوس في الخان",
                      "setting": "خان الخليلي وقت المغرب"}, "2026-12-21") == [],
   "yesterday's world counted against today")

# 6. the phrase is a re-ask, not a hard failure
ok(sd.is_reask("same world as today's other slot: premise 'rashid-mirror-room' already built today"),
   "the same-day world problem would kill the build instead of re-asking")

# 7. pick_premise never hands out a premise used today
#    Pinned date: the log above is written for 2026-12-21, and pick_premise asks today_rows() for
#    the real "today". Left unpinned, this assertion was about whatever day the suite happened to
#    run on and started failing on 2026-12-24 with nothing broken (main 2026-12-24).
(tmp / "premises.json").write_text(json.dumps({"premises": [
    {"id": "rashid-mirror-room", "setting": "بيت قديم في رشيد مليان مرايا"},
    {"id": "alex-corniche-wheel", "setting": "كورنيش الإسكندرية بالليل والبحر"},
]}, ensure_ascii=False), encoding="utf-8")
_real_today_rows = sd.today_rows
sd.today_rows = lambda day=None: _real_today_rows("2026-12-21")
picked, data, path = sd.pick_premise()
sd.today_rows = _real_today_rows
ok(picked["id"] == "alex-corniche-wheel", f"pick_premise handed out today's world: {picked.get('id')}")

sd.ROOT = old_root
if fails:
    print(f"{len(fails)} same-day-world assertion(s) failed")
    sys.exit(1)
print("same-day world: one world per day across both slots, re-asked at script time")
