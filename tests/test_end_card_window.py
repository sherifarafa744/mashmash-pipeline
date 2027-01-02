"""The question card must always have room (main 2027-01-02).

Two Shorts published with no end card while the build still reserved the tail for it: the card
window came out empty whenever the voice track ran to the end of the episode, and the caller built
no card at all. closing_card_windows now always leaves CARD_S seconds for it.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import assemble  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# the silent short that lost its card: voice generated at the episode's own length
q, t = assemble.closing_card_windows(17.8, 15.8, False, False)
ok(q is not None, "the silent short got no question window")
ok(q and q[1] - q[0] >= assemble.CARD_S - 0.01, f"card window too short: {q}")

# the same episode with the voice track running all the way to the end
q, t = assemble.closing_card_windows(17.8, 17.8, False, False)
ok(q is not None and q[1] - q[0] >= assemble.CARD_S - 0.01, f"a full-length voice killed the card: {q}")

# the long slot, not part one
q, t = assemble.closing_card_windows(43.0, 39.5, False, True)
ok(q is not None and q[1] - q[0] >= 1.5, f"long slot card window: {q}")

# part one: question card, then the gold PART 2 card
q, t = assemble.closing_card_windows(43.0, 39.5, True, True)
ok(q is not None and t is not None, f"part one windows: {q} {t}")
ok(q and t and q[1] <= t[0] + 0.01, f"question card overlaps the part 2 card: {q} {t}")

if fails:
    print(f"{len(fails)} end-card assertion(s) failed")
    raise SystemExit(1)
print("end card: a question always gets room, even when the voice runs to the end")
