"""A Short must not sit on a frozen frame (main 2026-12-13).

The 2026-12-13 18Z episode was static for 12.5s of its 41s: the last held beat carried a slow
push-in and the closing question card sat over it, so 26.2-39.0s never changed. The review found
the same shape on XfF8G0kC9aU two days earlier (26 of 41 seconds static). The pipeline had a
"frozen video (>1.5s)" line in checks.sh, but it only printed a number and never stopped a build.

This measures the built file, not the intent: it samples the video at 4 fps, compares each frame
with the one before it, and fails with a named reason when a stretch of the episode does not move.

Thresholds (a normal cut or a held beat is 2-3s, so 2.0s is generous):
  * no static stretch longer than 2.0s
  * total static time at most 12% of the episode
  * no static stretch longer than 1.5s in the final third

STATIC_CHECK=0 disables it. It never runs on a silent-caption-only episode differently: the
frames are the frames.
"""
import os, subprocess, sys

FPS = 4
W, H = 108, 192          # enough to see motion, small enough to read in pure Python
STATIC_DIFF = 1.2        # mean abs gray difference below this = the picture did not move
MAX_RUN = 2.0
MAX_SHARE = 0.12
MAX_RUN_LAST_THIRD = 1.5


def frame_diffs(path: str):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf",
                          f"fps={FPS},scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (W * H)
    if n < 4:
        raise SystemExit("static check: the video has too few frames to measure")
    diffs = []
    prev = raw[0:W * H]
    for k in range(1, n):
        cur = raw[k * W * H:(k + 1) * W * H]
        tot = 0
        for a, b in zip(prev, cur):
            tot += a - b if a > b else b - a
        diffs.append(tot / (W * H))
        prev = cur
    return diffs, n / FPS


def static_runs(diffs, fps=FPS, thr=STATIC_DIFF):
    """[(start_s, end_s, length_s)] for every stretch whose consecutive frames do not move."""
    runs, start = [], None
    for i, d in enumerate(diffs):
        if d < thr and start is None:
            start = i
        elif d >= thr and start is not None:
            runs.append((start / fps, (i + 1) / fps, (i + 1 - start) / fps))
            start = None
    if start is not None:
        runs.append((start / fps, len(diffs) / fps, (len(diffs) - start) / fps))
    return runs


def check(path: str):
    """(problems, runs, duration). Empty problems means the episode moves."""
    diffs, dur = frame_diffs(path)
    runs = static_runs(diffs)
    problems = []
    long_runs = [r for r in runs if r[2] > MAX_RUN]
    if long_runs:
        a, b, n = max(long_runs, key=lambda r: r[2])
        problems.append(f"static stretch of {n:.1f}s at {a:.1f}-{b:.1f}s (limit {MAX_RUN}s)")
    total = sum(r[2] for r in runs)
    if dur and total / dur > MAX_SHARE:
        problems.append(f"{total:.1f}s of {dur:.1f}s static ({100 * total / dur:.0f}%, limit "
                        f"{100 * MAX_SHARE:.0f}%)")
    last_third = [r for r in runs if r[1] > dur * 2 / 3 and r[2] > MAX_RUN_LAST_THIRD]
    if last_third:
        a, b, n = max(last_third, key=lambda r: r[2])
        problems.append(f"static stretch of {n:.1f}s at {a:.1f}-{b:.1f}s inside the final third")
    return problems, runs, dur


def main() -> None:
    if os.environ.get("STATIC_CHECK", "1") == "0":
        print("static check: disabled (STATIC_CHECK=0)")
        return
    path = sys.argv[1] if len(sys.argv) > 1 else "episode_final.mp4"
    problems, runs, dur = check(path)
    print(f"static check: {len(runs)} static stretch(es) in {dur:.1f}s", flush=True)
    for a, b, n in runs:
        print(f"  {a:.1f}-{b:.1f}s  {n:.1f}s", flush=True)
    if problems:
        print("STATIC CHECK: FAIL - " + "; ".join(problems), flush=True)
        raise SystemExit(1)
    print("STATIC CHECK: PASS - the picture keeps moving", flush=True)


if __name__ == "__main__":
    main()
