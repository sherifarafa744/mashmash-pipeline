"""The held-span diagnostic (main 2026-12-16).

The Aswan episode passed the static check with 0 static stretches while the review saw long
holds between cuts: changes at about 6.5, 11, 15.5, 21.5 and 32s in a 53s Short, leaving one 21s
stretch with nothing new to look at. A slow zoom over a still drawing is motion to the static
check and a held shot to a viewer, so this measures the gaps between cuts instead.

It is a diagnostic: it prints, it never gates, it never spends a redraw.
"""
import os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import static_check as sc  # noqa: E402

fails = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# 1. a SYNTHETIC series - five cuts in 53s, so one long gap. This pins the arithmetic of
# held_spans; it is not a measurement of any episode and must not be quoted as one. The Aswan
# review's timings were style transitions, not a cut list, and its real cuts are denser.
dur, fps = 53.0, sc.FPS
diffs = [0.4] * int(dur * fps)
for t in (6.5, 11.0, 15.5, 21.5, 32.0):
    diffs[int(t * fps)] = 40.0
spans = sc.held_spans(diffs, fps)
longest = max(spans, key=lambda r: r[2])
ok(abs(longest[2] - 21.0) < 0.6, f"five cuts in 53s do not name a 21s gap: {longest}")
ok(abs(longest[0] - 32.0) < 0.6, f"the gap does not start at the 32s cut: {longest}")
ok(len(spans) == 6, f"expected 6 spans from 5 cuts plus the head, got {len(spans)}")

# 2. a genuinely moving contrast: cuts every second must not look like a hold
moving = [0.4] * int(6 * fps)
for t in range(1, 6):
    moving[int(t * fps)] = 40.0
ok(max(r[2] for r in sc.held_spans(moving, fps)) <= 1.5,
   "a cut every second was reported as a long gap - that is cut detection, not stillness")

# 3. built files, if ffmpeg is here: three 5s holds against six 1s cuts
if shutil.which("ffmpeg"):
    tmp = tempfile.mkdtemp()
    try:
        def shot(path, secs, colour):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            f"color=c={colour}:s=1080x1920:d={secs},drawbox=x=200:y=400:w=600:h=800:"
                            f"color=0xcc4444:t=fill",
                            "-vf", f"zoompan=z='min(1+0.12*on/{max(secs * 30 - 1, 1)},1.12)':"
                                   f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={secs * 30}:"
                                   f"s=1080x1920:fps=30,format=yuv420p", "-t", str(secs), "-y", path],
                           check=True, capture_output=True)
        def concat(paths, out):
            lst = os.path.join(tmp, "l.txt")
            with open(lst, "w") as f:
                for p in paths:
                    f.write(f"file {p}\n")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                            "-c", "copy", "-y", out], check=True, capture_output=True)

        held = [os.path.join(tmp, f"h{i}.mp4") for i in range(3)]
        for i, p in enumerate(held):
            shot(p, 5, ["0x336699", "0x669933", "0x993366"][i])
        concat(held, os.path.join(tmp, "held.mp4"))

        quick = [os.path.join(tmp, f"q{i}.mp4") for i in range(6)]
        for i, p in enumerate(quick):
            shot(p, 1, "0x%02x%02x%02x" % (i * 40, 120 + i * 10, 200 - i * 20))
        concat(quick, os.path.join(tmp, "quick.mp4"))

        dh, _ = sc.frame_diffs(os.path.join(tmp, "held.mp4"))
        dq, _ = sc.frame_diffs(os.path.join(tmp, "quick.mp4"))
        longest_h = max(r[2] for r in sc.held_spans(dh))
        longest_q = max(r[2] for r in sc.held_spans(dq))
        ok(longest_h >= 4.5, f"a 5s hold was measured as {longest_h:.1f}s")
        ok(longest_q <= 1.5, f"1s cuts were measured as a {longest_q:.1f}s hold")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
else:
    print("held span: ffmpeg absent, built-file calibration skipped")

if fails:
    print(f"{len(fails)} held-span assertion(s) failed")
    raise SystemExit(1)
print("held span: gaps between cuts measure as gaps; cut detection is not stillness")
